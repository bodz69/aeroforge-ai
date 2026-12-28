"""One durable model attempt per request. Private recovery data never enters reports."""

import errno
import json
import os
import socket
import time
from dataclasses import asdict
from datetime import UTC, datetime
from urllib.error import URLError

from aeroforge.application.commander import publish
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.domain.core_release import digest
from aeroforge.domain.model import (
    BudgetExceeded, InvalidStructuredOutput, ModelResponse, ModelTimeout, ModelUsage, ProviderError, RevisionMismatch,
)
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from scripts import think_first
from scripts.master_exam_banks import Stop, read

ERRORS = (BudgetExceeded, InvalidStructuredOutput, ModelTimeout, ProviderError)


class Provider(OllamaProvider):
    def _request(self, path, deadline, payload=None):
        data = super()._request(path, deadline, payload)
        if path == "/api/chat" and data.get("done_reason") == "length":
            raise InvalidStructuredOutput("Truncated response")
        return data


def offline(error):
    if str(error).lower() == "server not reachable":
        return True
    cause = error.__cause__
    if isinstance(cause, URLError):
        cause = cause.reason
    return isinstance(cause, socket.gaierror) or isinstance(cause, OSError) and cause.errno in (
        errno.ECONNREFUSED, errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENOENT)


class Calls:
    def __init__(self, folder, retries, gateway=None):
        self.gateway = gateway or Gateway(ModelRegistry.load(), {"ollama": Provider()}, lambda _: None)
        self.folder, self.retries = folder, retries
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.begin()

    def begin(self):
        self.seconds = 0
        self.first = None
        self.paths = []

    def discard(self):
        for path in self.paths:
            path.unlink(missing_ok=True)

    def call(self, request, *, repair_invalid):
        assert not repair_invalid
        # Bind the response to the complete request, including repeat and
        # attempt. A kill during an unconfirmed call counts as a failed call.
        fingerprint = digest(json.dumps(asdict(request), sort_keys=True).encode())
        path = self.folder / fingerprint
        self.paths.append(path)
        while True:
            if path.exists():
                saved = read(path)
                self.seconds += saved["seconds"]
                if "error" in saved:
                    if saved["error"] == "revision":
                        raise Stop("Model revision changed during a call.")
                    error = next(c for c in ERRORS if c.__name__ == saved["error"])
                    raise error("Recorded attempt failed")
                response = ModelResponse(**dict(saved["response"], usage=ModelUsage(**saved["response"]["usage"])))
                break
            think_first.claim(0, 0, None)
            publish(path, dict(error="ProviderError", seconds=0))
            start = time.monotonic()
            try:
                response = self.gateway.call(request, repair_invalid=False)
            except RevisionMismatch:
                publish(path, dict(error="revision", seconds=0))
                raise Stop("Model revision changed during a call.") from None
            except ERRORS as exc:
                if isinstance(exc, ProviderError) and offline(exc):
                    with self.retries.open("a") as log:
                        log.write(json.dumps(dict(time=datetime.now(UTC).isoformat(),
                                                  reason="server not reachable")) + "\n")
                        log.flush()
                        os.fsync(log.fileno())
                    path.unlink()
                    think_first.release()
                    time.sleep(5)
                    continue
                seconds = time.monotonic() - start
                publish(path, dict(error=type(exc).__name__, seconds=seconds))
                self.seconds += seconds
                raise
            seconds = response.latency_ms / 1000
            publish(path, dict(response=asdict(response), seconds=seconds))
            self.seconds += seconds
            break
        if request.trace.attempt == 1:
            self.first = response.parsed
        return response
