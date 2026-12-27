import hashlib
import json
import runpy
import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from dataclasses import replace
from email.message import Message
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic
from unittest.mock import patch
from urllib.error import HTTPError

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.application.model_schema import parse_structured
from aeroforge.domain.model import (
    BudgetExceeded,
    InvalidStructuredOutput,
    ModelBudget,
    ModelRequest,
    ModelTimeout,
    ModelTrace,
    ProviderError,
    RevisionMismatch,
)
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider

DIGEST = "a" * 64
VALID_ANSWER = '{"answer":"four"}'


class BufferedSocket:
    """Socket methods used by HTTPConnection and BaseHTTPRequestHandler."""

    def __init__(self, response_to=None):
        self.data = bytearray()
        self.response_to = response_to

    def sendall(self, data: bytes) -> None:
        self.data.extend(data)

    def makefile(self, mode: str, buffering: int = -1) -> BytesIO:
        assert mode == "rb"
        return BytesIO(self.response_to(self.data) if self.response_to else self.data)

    def close(self) -> None:
        pass


@contextmanager
def ollama_server(
    digest: str, content: str = VALID_ANSWER,
) -> Iterator[tuple[str, list[tuple[str, object]]]]:
    requests: list[tuple[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            requests.append((self.path, None))
            self.send_json({"models": [{"name": "model:primary", "digest": digest}]})

        def do_POST(self) -> None:
            size = int(self.headers["Content-Length"])
            requests.append((self.path, json.loads(self.rfile.read(size))))
            self.send_json({
                "message": {"content": content, "tool_calls": [{"function": {"name": "repo.read"}}]},
                "prompt_eval_count": 21,
                "eval_count": 7,
            })

        def send_json(self, value: object) -> None:
            encoded = json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, _format: str, *args: object) -> None:
            pass

    with patch.dict("os.environ", {"no_proxy": "127.0.0.1"}):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        except PermissionError:
            # The restricted sandbox cannot create TCP sockets. Keep the real HTTP
            # client and threaded server handler, passing the wire bytes in memory.
            def respond(data: bytearray) -> bytearray:
                request = BufferedSocket()
                request.data.extend(data)
                with ThreadPoolExecutor(max_workers=1) as executor:
                    executor.submit(Handler, request, ("127.0.0.1", 0), None).result()
                return request.data[len(data):]

            def connect_client(client: HTTPConnection) -> None:
                assert client.host == "127.0.0.1"
                client.sock = BufferedSocket(respond)

            with patch.object(HTTPConnection, "connect", connect_client):
                yield "http://127.0.0.1:1", requests
        else:
            with server:
                worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
                worker.start()
                try:
                    yield f"http://127.0.0.1:{server.server_port}", requests
                finally:
                    server.shutdown()
                    worker.join()


class ModelGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.connection = self.enterContext(closing(connect(directory / "test.sqlite3")))
        migrate(self.connection)
        self.write_trace = SqliteModelTraces(self.connection).write
        self.registry_path = directory / "registry.json"
        self.req = ModelRequest(
            "primary", [{"role": "user", "content": "What is two plus two?"}], "Answer.v1", [],
            ModelBudget(256, 64, 2), ModelTrace("task-1", 2),
        )

    def registry(self, provider: str = "fake", fallback: str | None = None, **extra: object) -> ModelRegistry:
        primary = {
            "profile": "primary", "provider": provider, "model_id": "model:primary",
            "revision": DIGEST, "quantization": "Q4", "runtime_version": "1",
            "license": "Apache-2.0", "context_cap": 4096, "tool_call_mode": "native",
            "eval_snapshot": None, "fallback": fallback, **extra,
        }
        self.registry_path.write_text(json.dumps([
            primary,
            dict(primary, profile="backup", provider="backup", model_id="model:backup", fallback=None),
        ]))
        return ModelRegistry.load(self.registry_path)

    def outcomes(self) -> list[tuple[str, str]]:
        return self.connection.execute("SELECT profile, outcome FROM model_traces ORDER BY id").fetchall()

    def test_budget_rejected_before_provider_call(self) -> None:
        provider = FakeProvider([])
        gateway = Gateway(self.registry(fallback="backup"), {"fake": provider}, self.write_trace)
        req = replace(self.req, budget=replace(self.req.budget, max_input_tokens=1))
        with self.assertRaises(BudgetExceeded):
            gateway.call(req)
        self.assertEqual(provider.calls, [])
        self.assertEqual(self.outcomes(), [("primary", "budget_exceeded")])

    def test_timeout_falls_back_within_shared_deadline(self) -> None:
        stalled = Event()

        class StalledProvider(FakeProvider):
            def call(self, *args, **kwargs):
                stalled.wait()
                return super().call(*args, **kwargs)

        backup = FakeProvider([VALID_ANSWER])
        gateway = Gateway(
            self.registry(fallback="backup"),
            {"fake": StalledProvider([VALID_ANSWER]), "backup": backup}, self.write_trace,
        )
        try:
            response = gateway.call(replace(self.req, budget=replace(self.req.budget, deadline_s=0.5)))
        finally:
            stalled.set()
        self.assertEqual(response.parsed, {"answer": "four"})
        self.assertEqual(backup.calls[0].model_profile, "backup")
        self.assertEqual(self.outcomes(), [("primary", "timeout"), ("backup", "ok")])

    def test_timeout_and_provider_error_propagate_without_fallback(self) -> None:
        for error in (ModelTimeout("timed out"), ProviderError("unavailable")):
            with self.subTest(error=error):
                provider = FakeProvider([error])
                gateway = Gateway(self.registry(), {"fake": provider}, self.write_trace)
                with self.assertRaises(type(error)):
                    gateway.call(self.req)

    def test_provider_error_falls_back(self) -> None:
        gateway = Gateway(
            self.registry(fallback="backup"), {
                "fake": FakeProvider([ProviderError("unavailable")]),
                "backup": FakeProvider([VALID_ANSWER]),
            }, self.write_trace,
        )
        self.assertEqual(gateway.call(self.req).parsed, {"answer": "four"})
        self.assertEqual(self.outcomes(), [("primary", "provider_error"), ("backup", "ok")])

    def test_invalid_json_is_repaired_and_traced(self) -> None:
        provider = FakeProvider(["broken JSON", VALID_ANSWER])
        gateway = Gateway(self.registry(), {"fake": provider}, self.write_trace)
        response = gateway.call(self.req)
        self.assertEqual(response.parsed, {"answer": "four"})
        self.assertEqual(len(provider.calls), 2)
        self.assertEqual(provider.calls[1].messages[:-1], self.req.messages)
        self.assertIn("valid JSON", provider.calls[1].messages[-1]["content"])
        self.assertEqual(self.outcomes(), [("primary", "invalid_structured_output"), ("primary", "ok")])

    def test_invalid_twice_raises_without_fallback(self) -> None:
        provider = FakeProvider(["broken JSON", '{"answer":7}'])
        gateway = Gateway(self.registry(fallback="backup"), {"fake": provider}, self.write_trace)
        with self.assertRaises(InvalidStructuredOutput):
            gateway.call(self.req)
        self.assertEqual(len(provider.calls), 2)
        self.assertEqual(self.outcomes(), [("primary", "invalid_structured_output")] * 2)

    def test_ollama_payload_and_trace(self) -> None:
        with ollama_server(DIGEST) as (url, requests):
            with patch.dict("os.environ", {"AEROFORGE_OLLAMA_URL": url}):
                provider = OllamaProvider()
            gateway = Gateway(self.registry("ollama"), {"ollama": provider}, self.write_trace)
            response = gateway.call(replace(self.req, tools=["repo.read"]))

        self.assertEqual(response.parsed, {"answer": "four"})
        self.assertEqual(response.model_revision, DIGEST)
        self.assertEqual(response.tool_calls, [{"function": {"name": "repo.read"}}])
        self.assertEqual([path for path, _ in requests], ["/api/tags", "/api/chat"])
        self.assertEqual(requests[1][1], {
            "model": "model:primary",
            "messages": self.req.messages,
            "stream": False,
            "think": False,
            "keep_alive": "5m",
            "options": {"num_predict": 64, "num_ctx": 4096},
            "format": json.loads((MODEL_CONTRACTS / "Answer.v1.json").read_text()),
            "tools": [{
                "type": "function",
                "function": {"name": "repo.read", "parameters": {"type": "object", "properties": {}}},
            }],
        })
        row = self.connection.execute(
            """SELECT task_id, attempt, request_hash, registry_sha256, profile, provider, model_id,
                      revision, observed_revision, latency_ms, provider_latency_ms,
                      input_tokens, output_tokens, outcome FROM model_traces"""
        ).fetchone()
        self.assertEqual(row[:2], ("task-1", 2))
        self.assertRegex(row[2], r"^[0-9a-f]{64}$")
        self.assertEqual(row[3], hashlib.sha256(self.registry_path.read_bytes()).hexdigest())
        self.assertEqual(row[4:9], ("primary", "ollama", "model:primary", DIGEST, DIGEST))
        self.assertGreater(row[9], 0)
        self.assertGreater(row[10], 0)
        self.assertEqual(row[11:], (21, 7, "ok"))

    def test_profile_sampling_reaches_ollama(self) -> None:
        sampling = {"temperature": 0.6, "presence_penalty": 0.0}
        with ollama_server(DIGEST) as (url, requests):
            Gateway(self.registry("ollama", sampling=sampling), {"ollama": OllamaProvider(url)}, self.write_trace).call(self.req)
        self.assertEqual(requests[1][1]["options"], {"num_predict": 64, "num_ctx": 4096, **sampling})
        for bad in ({}, {"seed": 1}, {"temperature": True}, {"temperature": -1}, {"temperature": "0.6"}, [0.6]):
            with self.subTest(sampling=bad), self.assertRaisesRegex(ValueError, "Invalid sampling"):
                self.registry(sampling=bad)
        entries = ModelRegistry.load().entries
        # The profiles behind every published result keep the model's own defaults.
        self.assertEqual({name for name, entry in entries.items() if entry.sampling is not None},
                         {"precise_qwen35", "precise_qwen35_think"})

    def test_ollama_error_text_is_kept(self) -> None:
        error = HTTPError("http://x/api/tags", 500, "Internal Server Error", Message(), BytesIO(b'{"error":"bad tool call"}'))
        with patch("aeroforge.infrastructure.model_gateway.ollama.urlopen", side_effect=error):
            with self.assertRaisesRegex(ProviderError, "HTTP 500 .*bad tool call"):
                OllamaProvider("http://x")._request("/api/tags", monotonic() + 60)

    def test_revision_mismatch_prevents_chat(self) -> None:
        actual_digest = "b" * 64
        with ollama_server(actual_digest) as (url, requests):
            gateway = Gateway(
                self.registry("ollama", fallback="backup"), {"ollama": OllamaProvider(url)}, self.write_trace,
            )
            with self.assertRaises(RevisionMismatch):
                gateway.call(self.req)
        self.assertEqual(requests, [("/api/tags", None)])
        self.assertEqual(self.outcomes(), [("primary", "revision_mismatch")])
        self.assertEqual(
            self.connection.execute("SELECT revision, observed_revision FROM model_traces").fetchone(),
            (DIGEST, actual_digest),
        )

    def test_smoke_reports_schema_validity_in_json(self) -> None:
        self.registry("ollama")
        script = Path(__file__).resolve().parents[2] / "scripts" / "model_smoke.py"
        for ok, content in ((True, VALID_ANSWER), (False, '{"answer":42}')):
            stdout = StringIO()
            with self.subTest(ok=ok), ollama_server(DIGEST, content) as (url, _):
                with (
                    patch.dict("os.environ", {
                        "AEROFORGE_OLLAMA_URL": url,
                        "AEROFORGE_DATA_DIR": str(self.registry_path.parent / "smoke"),
                    }),
                    patch("sys.argv", [str(script), "--profile", "primary", "--registry", str(self.registry_path)]),
                    redirect_stdout(stdout),
                    redirect_stderr(StringIO()),
                    self.assertRaises(SystemExit) as result,
                ):
                    runpy.run_path(str(script), run_name="__main__")
            self.assertEqual(result.exception.code, 0 if ok else 1)
            summary = json.loads(stdout.getvalue())
            self.assertIs(summary["ok"], ok)
            self.assertGreater(summary["latency_ms"], 0)
            self.assertEqual(summary["model_revision"], DIGEST if ok else None)


def test_schema_subset() -> None:
    schema = {
        "type": "object",
        "required": ["items"],
        "properties": {"items": {"type": "array", "items": {"enum": [1, "yes"]}}},
        "additionalProperties": {"type": "boolean"},
    }
    assert parse_structured('{"items":[1,"yes"],"extra":true}', schema) == {
        "items": [1, "yes"], "extra": True,
    }
    for content in ('{}', '{"items":[true]}', '{"items":"yes"}', '{"items":[],"extra":1}'):
        with unittest.TestCase().assertRaises(InvalidStructuredOutput):
            parse_structured(content, schema)
