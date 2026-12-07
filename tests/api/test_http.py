import hashlib
import json
import os
import subprocess
import sys
from contextlib import closing
from http.client import HTTPResponse
from pathlib import Path
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import pytest

from aeroforge.api.server import TEXT_LIMIT, ApiConfig, ApiHandler
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.tasks import TaskService
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue


@pytest.fixture
def server(tmp_path: Path) -> ApiConfig:
    ui = tmp_path / "dist"
    ui.mkdir()
    (ui / "index.html").write_text("AeroForge")
    (ui / "entry.js").write_text("export {}")
    outside = tmp_path / "outside.txt"
    outside.write_text("private")
    (ui / "escape.txt").symlink_to(outside)
    return ApiConfig(tmp_path / "data", "test-token", "reviewer", ui_root=ui)


def request(
    server: ApiConfig, method: str, path: str, *, token: str | None = "test-token", body: object = None,
) -> tuple[int, dict[str, str], Any]:
    headers = [f"{method} {path} HTTP/1.1", "Host: localhost"]
    if token is not None:
        headers.append("Authorization: Bearer " + token)
    payload = json.dumps(body).encode() if body is not None else b""
    if body is not None:
        headers.extend(("Content-Type: application/json", f"Content-Length: {len(payload)}"))
    incoming = BytesIO("\r\n".join([*headers, "", ""]).encode() + payload)
    outgoing = BytesIO()

    class Handler(ApiHandler):
        def setup(self) -> None:
            self.rfile = incoming
            self.wfile = outgoing

        def finish(self) -> None:
            pass

    Handler(None, ("127.0.0.1", 0), SimpleNamespace(config=server))
    outgoing.seek(0)
    with closing(HTTPResponse(SimpleNamespace(makefile=lambda _: outgoing))) as response:
        response.begin()
        data = response.read()
        if response.getheader("Content-Type", "").startswith("application/json"):
            data = json.loads(data)
        return response.status, dict(response.getheaders()), data


def enqueue(server: ApiConfig) -> str:
    status, _, payload = request(
        server, "POST", "/api/experiments", body={"goal": "Hover in SITL", "profile": "test-profile"},
    )
    assert status == 202
    return payload["task_id"]


def test_authentication_and_health(server: ApiConfig) -> None:
    for method, path in (("GET", "/api/tasks"), ("POST", "/api/experiments"), ("GET", "/api/unknown")):
        for token in (None, "incorrect"):
            status, headers, data = request(server, method, path, token=token)
            assert status == 401
            assert headers["WWW-Authenticate"] == 'Bearer realm="AeroForge"'
            assert data == {"error": "Bearer token required"}
    status, headers, data = request(server, "GET", "/api/health", token=None)
    assert status == 200
    assert data["db"]["ok"] is True
    assert data["queue"]["depth"] == 0
    assert "Access-Control-Allow-Origin" not in headers


def test_static_and_traversal(server: ApiConfig) -> None:
    status, headers, body = request(server, "GET", "/", token=None)
    assert status == 200
    assert body == b"AeroForge"
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    assert headers["Content-Security-Policy"] == "default-src 'self'"
    assert request(server, "GET", "/entry.js")[1]["Content-Type"] == "text/javascript; charset=utf-8"
    for path in (
        "/../outside.txt", "/%2e%2e/outside.txt", "/escape.txt", "/api/tasks/%2e%2e",
        "/api/tasks/a%2fb", "/api/artifacts/a%5cb/revisions", "/api/experiments/%00",
    ):
        assert request(server, "GET", path)[0] in (400, 404)


def test_task_list_detail_enqueue_and_cancel(server: ApiConfig) -> None:
    task_id = enqueue(server)
    status, _, data = request(server, "GET", "/api/tasks?state=READY&limit=1")
    assert status == 200
    summary, = data["tasks"]
    assert summary == {
        "id": task_id, "project_id": "uav", "requirement_version_id": f"uav-{task_id}",
        "state": "READY", "attempt": 0, "last_error": None,
    }
    status, _, detail = request(server, "GET", f"/api/tasks/{task_id}")
    assert status == 200
    assert detail == {**summary, "attempts": [], "audit_events": detail["audit_events"]}
    event, = detail["audit_events"]
    assert (event["from_state"], event["to_state"], event["actor"]) == ("DRAFT", "READY", "reviewer")
    status, _, experiments = request(server, "GET", "/api/experiments")
    assert status == 200
    experiment, = experiments["experiments"]
    assert experiment == {
        "task_id": task_id, "state": "READY", "run_id": hashlib.sha256(task_id.encode()).hexdigest()[:32],
        "admission": None, "verdict": None,
    }
    assert request(server, "GET", f"/api/experiments/{task_id}")[2] == {
        **experiment, "contract": None, "verification_checks": [], "telemetry": [],
    }
    status, _, cancelled = request(server, "POST", f"/api/tasks/{task_id}/cancel")
    assert (status, cancelled) == (200, {"id": task_id, "state": "CANCELLED"})
    assert request(server, "GET", "/api/tasks?state=READY")[2] == {"tasks": []}
    assert request(server, "GET", f"/api/tasks/{task_id}")[2]["state"] == "CANCELLED"


def test_enqueued_input_is_available_to_worker(server: ApiConfig) -> None:
    task_id = enqueue(server)
    with closing(connect(server.database)) as db:
        queue = SqliteWorkerQueue(db)
        lease = queue.claim_next("test-worker", 30)
        assert lease is not None and lease.task_id == task_id
        queue.start(lease)
        control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(server.data_dir))
        task, goal, profile = control.experiment_input(lease.task_id)
        assert (task.id, task.kind, goal, profile) == (task_id, "uav_experiment", "Hover in SITL", "test-profile")


def test_content_limit(server: ApiConfig) -> None:
    enqueue(server)
    cas = FileSystemCAS(server.data_dir)
    with closing(connect(server.database)) as db:
        db.execute("INSERT INTO artifacts VALUES ('a', 'example', 'uav')")
        for revision, length in ((1, TEXT_LIMIT), (2, TEXT_LIMIT + 1)):
            digest = cas.put(b"x" * length).name
            db.execute(
                """INSERT INTO artifact_revisions
                   (artifact_id, revision, content_sha256, manifest_sha256, manifest_json)
                   VALUES ('a', ?, ?, 'digest', '{}')""", (revision, digest),
            )
    status, _, data = request(server, "GET", "/api/artifacts/a/revisions/1/content")
    assert status == 200 and len(data["content"]) == TEXT_LIMIT
    assert request(server, "GET", "/api/artifacts/a/revisions/2/content")[0] == 413


def test_approval_uses_configured_identity(server: ApiConfig) -> None:
    task_id = enqueue(server)
    with closing(connect(server.database)) as db:
        result = db.execute(
            """INSERT INTO audit_events
               (actor, event_type, project_id, requested_task_id, tool, request_sha256, policy_sha256, outcome)
               VALUES ('code', 'tool.call', 'uav', ?, 'example-tool', 'hash', 'policy', 'APPROVAL_REQUIRED')""",
            (task_id,),
        )
        approval_id = result.lastrowid
    route = f"/api/approvals/{approval_id}"
    status, _, data = request(server, "POST", route, body={"decision": "APPROVE", "approver": "spoofed"})
    assert (status, data) == (200, {"approval_id": approval_id, "decision": "APPROVE", "approver": "reviewer"})
    assert request(server, "POST", route, body={"decision": "REJECT"})[0] == 409
    with closing(connect(server.database)) as db:
        assert db.execute("SELECT task_id, tool, request_sha256 FROM approvals").fetchone() == (
            task_id, "example-tool", "hash",
        )


def test_cli_refuses_non_loopback(tmp_path: Path) -> None:
    data = tmp_path / "unused"
    process = subprocess.run(
        [sys.executable, "-m", "aeroforge.api", "serve", "--data-dir", str(data), "--host", "0.0.0.0", "--port", "0"],
        env={**os.environ, "AEROFORGE_API_TOKEN": "test-token"}, capture_output=True, text=True, timeout=5,
    )
    assert process.returncode == 2
    assert "Non-loopback host requires --allow-remote" in process.stderr
    assert not data.exists()


def test_experiment_evidence_is_downsampled(server: ApiConfig) -> None:
    task_id = enqueue(server)
    cas = FileSystemCAS(server.data_dir)
    telemetry = b"\n".join(
        json.dumps({"t": i, "north": i / 10, "east": 0, "rel_alt": None, "ignored": True}).encode()
        for i in range(1001)
    )
    check = {"name": "telemetry_rate", "ok": True, "detail": "Rate within bounds"}
    artifacts = {
        "contract.json": json.dumps({"experiment_id": "example"}).encode(),
        "verification.json": json.dumps({"verdict": "PASS", "checks": [check]}).encode(),
        "evidence/telemetry.jsonl": telemetry,
    }
    with closing(connect(server.database)) as db:
        for index, (name, data) in enumerate(artifacts.items()):
            digest = cas.put(data).name
            db.execute("INSERT INTO artifacts VALUES (?, ?, 'uav')", (index, f"{task_id}/{name}"))
            db.execute(
                "INSERT INTO artifact_revisions VALUES (?, 1, ?, 'digest', '{}', 'FINALIZED')",
                (index, digest),
            )
    status, _, detail = request(server, "GET", f"/api/experiments/{task_id}")
    assert status == 200
    assert detail["admission"] == "ADMITTED"
    assert detail["contract"] == {"experiment_id": "example"}
    assert detail["verification_checks"] == [check]
    assert detail["verdict"] == "PASS"
    assert len(detail["telemetry"]) == 500
    assert detail["telemetry"][0] == {"t": 0, "north": 0, "east": 0, "rel_alt": None}
    assert detail["telemetry"][-1]["t"] == 1000
