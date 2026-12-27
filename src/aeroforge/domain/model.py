"""Provider-neutral model calls and trace records."""

from collections.abc import Mapping
from dataclasses import dataclass

type JsonObject = dict[str, object]


@dataclass(frozen=True, slots=True)
class ModelBudget:
    max_input_tokens: int
    max_output_tokens: int
    deadline_s: float


@dataclass(frozen=True, slots=True)
class ModelTrace:
    task_id: str
    attempt: int


@dataclass(frozen=True, slots=True)
class ModelRequest:
    model_profile: str
    messages: list[Mapping[str, object]]
    response_schema: str | None
    tools: list[str | Mapping[str, object]]
    budget: ModelBudget
    trace: ModelTrace


@dataclass(frozen=True, slots=True)
class ModelUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ModelResponse:
    content: str
    parsed: object
    tool_calls: list[JsonObject]
    usage: ModelUsage
    latency_ms: float
    model_revision: str


@dataclass(frozen=True, slots=True)
class ModelProfile:
    profile: str
    provider: str
    model_id: str
    revision: str
    quantization: str
    runtime_version: str
    license: str
    context_cap: int
    tool_call_mode: str
    eval_snapshot: str | None
    fallback: str | None
    thinking: bool = False
    # None leaves the model's own defaults in place.
    sampling: Mapping[str, float] | None = None


@dataclass(frozen=True, slots=True)
class ModelCallTrace:
    trace: ModelTrace
    request_hash: str
    registry_sha256: str
    profile: ModelProfile
    observed_revision: str | None
    latency_ms: float
    provider_latency_ms: float | None
    estimated_input_tokens: int
    usage: ModelUsage
    outcome: str


class ModelTimeout(TimeoutError):
    """A model call ran out of time."""


class InvalidStructuredOutput(ValueError):
    """A response failed JSON parsing or schema validation."""


class BudgetExceeded(ValueError):
    """The request or response exceeded a configured token limit."""


class ProviderError(RuntimeError):
    """A provider could not fulfill the request."""


class RevisionMismatch(ProviderError):
    """The model's observed revision differs from the configured digest."""

    def __init__(self, expected: str, actual: str) -> None:
        self.expected = expected
        self.actual = actual
        super().__init__(f"Expected model revision {expected}, got {actual}")
