"""Enforce model budgets and normalize provider outcomes."""

import hashlib
import json
import math
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from threading import Thread
from time import monotonic
from typing import Protocol

from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.application.model_schema import load_schema, parse_structured
from aeroforge.domain.model import (
    BudgetExceeded,
    InvalidStructuredOutput,
    JsonObject,
    ModelCallTrace,
    ModelProfile,
    ModelRequest,
    ModelResponse,
    ModelTimeout,
    ModelUsage,
    ProviderError,
    RevisionMismatch,
)


@dataclass(frozen=True, slots=True)
class SeededRequest(ModelRequest):
    """Keep sampling overrides in the request fingerprint and out of the messages."""
    seed: int


class ModelProvider(Protocol):
    def call(
        self, request: ModelRequest, profile: ModelProfile, *,
        schema: JsonObject | None, timeout_s: float,
    ) -> ModelResponse: ...


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise ModelTimeout("Model deadline expired")
    return remaining


class Gateway:
    def __init__(
        self, registry: ModelRegistry, providers: Mapping[str, ModelProvider],
        write_trace: Callable[[ModelCallTrace], None], *, schema_dir: Path = MODEL_CONTRACTS,
    ) -> None:
        self.registry = registry
        self.providers = providers
        self.write_trace = write_trace
        self.schema_dir = schema_dir

    def call(
        self, request: ModelRequest, *, allow_tool_calls: bool = False, repair_invalid: bool = True,
    ) -> ModelResponse:
        start = monotonic()
        profile = self.registry.entries[request.model_profile]
        if isinstance(request, SeededRequest):
            profile = replace(profile, sampling={**(profile.sampling or {}), "seed": request.seed})
        request = replace(
            request, messages=[dict(message) for message in request.messages],
            tools=[tool if isinstance(tool, str) else dict(tool) for tool in request.tools],
        )
        fallback = profile.fallback
        timeout = request.budget.deadline_s
        if not math.isfinite(timeout):
            raise ModelTimeout("Model deadline must be finite")
        deadline = start + timeout
        # Reserve half the shared deadline for the fallback if the primary stalls.
        attempt_deadline = start + timeout / 2 if fallback else deadline
        schema = (
            load_schema(self.schema_dir, request.response_schema)
            if request.response_schema is not None else None
        )
        current = request
        repaired = False
        while True:
            try:
                response = self._attempt(current, profile, schema, attempt_deadline, allow_tool_calls)
                return replace(response, latency_ms=(monotonic() - start) * 1000)
            except InvalidStructuredOutput:
                if repaired or not repair_invalid:
                    raise
                repaired = True
                current = replace(current, messages=[
                    *current.messages,
                    {"role": "user", "content": "Return only valid JSON matching the required schema."},
                ])
            except RevisionMismatch:
                raise
            except (ModelTimeout, ProviderError):
                if fallback is None or monotonic() >= deadline:
                    raise
                profile = self.registry.entries[fallback]
                current = replace(request, model_profile=fallback)
                attempt_deadline = deadline
                fallback = None

    def _attempt(
        self, request: ModelRequest, profile: ModelProfile,
        schema: JsonObject | None, deadline: float, allow_tool_calls: bool,
    ) -> ModelResponse:
        start = monotonic()
        request_hash = hashlib.sha256(_json(asdict(request)).encode()).hexdigest()
        chars = sum(len(_json(message)) for message in request.messages)
        chars += sum(len(_json(tool)) for tool in request.tools)
        estimated_tokens = (chars + 3) // 4
        budget = request.budget
        response = None
        observed_revision = None
        outcome = "error"
        try:
            if (
                budget.max_input_tokens < estimated_tokens
                or budget.max_output_tokens < 1
                or estimated_tokens + budget.max_output_tokens > profile.context_cap
            ):
                raise BudgetExceeded(f"Token budget exceeded for profile {profile.profile}")
            _remaining(deadline)
            provider = self.providers.get(profile.provider)
            if provider is None:
                raise ProviderError(f"No provider registered for {profile.provider}")
            response = self._invoke(provider, request, profile, schema, deadline)
            observed_revision = response.model_revision
            if observed_revision.removeprefix("sha256:") != profile.revision.removeprefix("sha256:"):
                raise RevisionMismatch(profile.revision, observed_revision)
            usage = response.usage
            if (
                (usage.input_tokens is not None and usage.input_tokens > budget.max_input_tokens)
                or (usage.output_tokens is not None and usage.output_tokens > budget.max_output_tokens)
            ):
                raise BudgetExceeded(f"Provider usage exceeded budget for profile {profile.profile}")
            parsed = None
            if schema is not None and not (allow_tool_calls and response.tool_calls):
                parsed = parse_structured(response.content, schema)
            _remaining(deadline)
            outcome = "ok"
            return replace(response, parsed=parsed)
        except RevisionMismatch as exc:
            observed_revision = exc.actual
            outcome = "revision_mismatch"
            raise
        except BudgetExceeded:
            outcome = "budget_exceeded"
            raise
        except ModelTimeout:
            outcome = "timeout"
            raise
        except InvalidStructuredOutput:
            outcome = "invalid_structured_output"
            raise
        except ProviderError:
            outcome = "provider_error"
            raise
        finally:
            self.write_trace(ModelCallTrace(
                trace=request.trace, request_hash=request_hash, registry_sha256=self.registry.sha256,
                profile=profile, observed_revision=observed_revision,
                latency_ms=(monotonic() - start) * 1000,
                provider_latency_ms=response.latency_ms if response is not None else None,
                estimated_input_tokens=estimated_tokens,
                usage=response.usage if response is not None else ModelUsage(), outcome=outcome,
            ))

    @staticmethod
    def _invoke(
        provider: ModelProvider, request: ModelRequest, profile: ModelProfile,
        schema: JsonObject | None, deadline: float,
    ) -> ModelResponse:
        result: Future[ModelResponse] = Future()

        def invoke() -> None:
            try:
                result.set_result(provider.call(
                    request, profile, schema=schema, timeout_s=_remaining(deadline),
                ))
            except BaseException as exc:
                result.set_exception(exc)

        # A transport that blocks past its timeout must not hold up the gateway.
        Thread(target=invoke, daemon=True).start()
        try:
            return result.result(timeout=_remaining(deadline))
        except TimeoutError as exc:
            raise ModelTimeout(f"Model call timed out for profile {profile.profile}") from exc
