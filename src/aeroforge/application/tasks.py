"""Commands for changing task state."""

from contextlib import AbstractContextManager
from typing import Protocol

from aeroforge.domain.task import InvalidTransition, Task, TaskState, transition


class TaskNotFound(LookupError):
    """No task exists with the requested ID."""


class TaskRepository(Protocol):
    """Persistence operations for the task state command."""

    def transaction(self) -> AbstractContextManager[None]:
        """Start a write transaction before reading task state."""
        ...

    def get(self, task_id: str) -> Task: ...

    def requirement_is_frozen(self, task_id: str) -> bool: ...

    def update_state(self, task: Task) -> None: ...

    def record_state_change(self, before: Task, after: Task, actor: str) -> None:
        """Append the audit and outbox records for the same state change."""
        ...


class TaskService:
    def __init__(self, repository: TaskRepository) -> None:
        self.repository = repository

    def change_state(self, task_id: str, to: TaskState, actor: str) -> Task:
        with self.repository.transaction():
            before = self.repository.get(task_id)
            after = transition(before, to)
            if to is TaskState.READY and not self.repository.requirement_is_frozen(task_id):
                raise InvalidTransition(f"Task {task_id} requires a frozen requirement to move to ready")
            self.repository.update_state(after)
            self.repository.record_state_change(before, after, actor)
        return after
