"""Deterministic provider that returns scripted responses or raises scripted errors."""

from collections import deque
from collections.abc import Iterable
from dataclasses import replace
from threading import Lock

from aeroforge.domain.model import (
    JsonObject,
    ModelProfile,
    ModelRequest,
    ModelResponse,
    ModelUsage,
)


class FakeProvider:
    def __init__(self, results: Iterable[ModelResponse | str | Exception]) -> None:
        self._results = deque(results)
        self._lock = Lock()
        self.calls: list[ModelRequest] = []

    def call(
        self, request: ModelRequest, profile: ModelProfile, *,
        schema: JsonObject | None, timeout_s: float,
    ) -> ModelResponse:
        with self._lock:
            self.calls.append(request)
            if not self._results:
                raise AssertionError("Unexpected fake model call")
            result = self._results.popleft()
        if isinstance(result, Exception):
            raise result
        if isinstance(result, ModelResponse):
            return replace(result)
        return ModelResponse(
            content=result, parsed=None, tool_calls=[], usage=ModelUsage(),
            latency_ms=0, model_revision=profile.revision,
        )
