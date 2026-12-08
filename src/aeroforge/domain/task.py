"""Task state and its permitted transitions."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType


class TaskState(StrEnum):
    DRAFT = "DRAFT"
    READY = "READY"
    LEASED = "LEASED"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    RETRY_WAIT = "RETRY_WAIT"
    DEAD_LETTER = "DEAD_LETTER"
    CANCELLING = "CANCELLING"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"


ALLOWED_TRANSITIONS: Mapping[TaskState, frozenset[TaskState]] = MappingProxyType({
    TaskState.DRAFT: frozenset({TaskState.READY}),
    TaskState.READY: frozenset({TaskState.LEASED}),
    TaskState.LEASED: frozenset({TaskState.RUNNING, TaskState.READY}),
    TaskState.RUNNING: frozenset({
        TaskState.VERIFYING,
        TaskState.FAILED,
        TaskState.WAITING_APPROVAL,
        TaskState.RETRY_WAIT,
        TaskState.DEAD_LETTER,
        TaskState.CANCELLING,
        TaskState.INTERRUPTED,
    }),
    TaskState.VERIFYING: frozenset({TaskState.COMPLETED, TaskState.READY, TaskState.FAILED}),
    TaskState.COMPLETED: frozenset(),
    TaskState.FAILED: frozenset(),
    TaskState.WAITING_APPROVAL: frozenset({TaskState.READY}),
    TaskState.RETRY_WAIT: frozenset({TaskState.READY}),
    TaskState.DEAD_LETTER: frozenset(),
    TaskState.CANCELLING: frozenset({TaskState.CANCELLED}),
    TaskState.CANCELLED: frozenset(),
    TaskState.INTERRUPTED: frozenset({TaskState.READY, TaskState.FAILED}),
})


@dataclass(frozen=True, slots=True)
class Task:
    id: str
    state: TaskState


@dataclass(frozen=True, slots=True)
class Lease:
    task_id: str
    token: int
    worker_id: str
    duration_s: float


@dataclass(frozen=True, slots=True)
class RecordedEffect:
    task_id: str
    idempotency_key: str
    token: int


class StaleLease(RuntimeError):
    """The lease has expired or no longer grants ownership of the task."""


class InvalidTransition(ValueError):
    """The requested change is unavailable from the task's current state."""


def transition(task: Task, to: TaskState) -> Task:
    """Return a new task in the requested state if the state graph permits it."""
    if not isinstance(to, TaskState) or to not in ALLOWED_TRANSITIONS[task.state]:
        raise InvalidTransition(f"Task {task.id} cannot move from {task.state} to {to}")
    return replace(task, state=to)
