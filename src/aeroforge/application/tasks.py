"""Commands for changing task state."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from aeroforge.domain.task import InvalidTransition, Task, TaskState, transition


class TaskNotFound(LookupError):
    """No task exists with the requested ID."""


class FrozenRequirementNotFound(LookupError):
    """No frozen requirement exists with the requested version ID."""


class TaskKind(StrEnum):
    RESEARCH = "research"
    PLANNER = "planner"
    CODE = "code"
    DESIGN = "design"
    UAV_EXPERIMENT = "uav_experiment"
    UAV_PREFLIGHT = "uav_preflight"
    UAV_GEOFENCE = "uav_geofence"
    UAV_DIAGNOSE = "uav_diagnose"
    UAV_CALC = "uav_calc"
    UAV_SKILL = "uav_skill"
    REVIEWER = "reviewer"
    KNOWLEDGE_CURATOR = "knowledge_curator"


@dataclass(frozen=True)
class TaskDefinition:
    id: str
    project_id: str
    requirement_version_id: str
    kind: TaskKind


@dataclass(frozen=True)
class FrozenRequirement:
    id: str
    project_id: str
    sha256: str


@dataclass(frozen=True)
class TaskReason:
    code: str
    detail: str


class TaskRepository(Protocol):
    """Persistence operations for the task state command."""

    def transaction(self) -> AbstractContextManager[None]:
        """Start a write transaction before reading task state."""
        ...

    def get(self, task_id: str) -> Task: ...

    def create(self, definition: TaskDefinition) -> None: ...

    def frozen_requirement(self, requirement_version_id: str) -> FrozenRequirement: ...

    def requirement_is_frozen(self, task_id: str) -> bool: ...

    def update_state(self, task: Task) -> None: ...

    def record_state_change(
        self, before: Task, after: Task, actor: str, *, reason: TaskReason | None = None,
    ) -> None:
        """Append the audit and outbox records for the same state change."""
        ...


class TaskService:
    def __init__(self, repository: TaskRepository) -> None:
        self.repository = repository

    def frozen_requirement(self, requirement_version_id: str) -> FrozenRequirement:
        return self.repository.frozen_requirement(requirement_version_id)

    def change_state(
        self, task_id: str, to: TaskState, actor: str, *, reason: TaskReason | None = None,
    ) -> Task:
        with self.repository.transaction():
            return self._change_state(task_id, to, actor, reason=reason)

    def enqueue(
        self, definition: TaskDefinition, actor: str, *, prepare: Callable[[], None],
    ) -> Task:
        """Create a task and put it in the durable ready queue."""
        with self.repository.transaction():
            prepare()
            self.repository.create(definition)
            return self._change_state(definition.id, TaskState.READY, actor)

    def start(self, definition: TaskDefinition, actor: str) -> Task:
        """Create a typed task and start it inline in one transaction."""
        with self.repository.transaction():
            self.repository.create(definition)
            self._change_state(definition.id, TaskState.READY, actor)
            self._change_state(definition.id, TaskState.LEASED, actor)
            return self._change_state(definition.id, TaskState.RUNNING, actor)

    def finish(
        self, task_id: str, actor: str, *, passed: bool, reason: TaskReason | None = None,
    ) -> Task:
        with self.repository.transaction():
            self._change_state(task_id, TaskState.VERIFYING, actor)
            terminal = TaskState.COMPLETED if passed else TaskState.FAILED
            return self._change_state(task_id, terminal, actor, reason=reason)

    def _change_state(
        self, task_id: str, to: TaskState, actor: str, *, reason: TaskReason | None = None,
    ) -> Task:
        before = self.repository.get(task_id)
        after = transition(before, to)
        if to is TaskState.READY and not self.repository.requirement_is_frozen(task_id):
            raise InvalidTransition(f"Task {task_id} requires a frozen requirement to move to ready")
        self.repository.update_state(after)
        if reason is None:
            self.repository.record_state_change(before, after, actor)
        else:
            self.repository.record_state_change(before, after, actor, reason=reason)
        return after
