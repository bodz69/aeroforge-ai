"""SQLite implementation of the task repository."""

import json
import sqlite3
from contextlib import AbstractContextManager

from aeroforge.application.tasks import (
    FrozenRequirement,
    FrozenRequirementNotFound,
    TaskDefinition,
    TaskNotFound,
    TaskReason,
    TaskRepository,
)
from aeroforge.domain.task import InvalidTransition, Task, TaskState
from aeroforge.infrastructure.db import write_transaction


class SqliteTaskRepository(TaskRepository):
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def transaction(self) -> AbstractContextManager[None]:
        return write_transaction(self.connection)

    def create(self, definition: TaskDefinition) -> None:
        self.connection.execute(
            "INSERT INTO tasks (id, project_id, requirement_version_id, idempotency_key) "
            "VALUES (?, ?, ?, ?)",
            (definition.id, definition.project_id, definition.requirement_version_id,
             f"orchestrator:{definition.kind}:{definition.id}"),
        )

    def frozen_requirement(self, requirement_version_id: str) -> FrozenRequirement:
        row = self.connection.execute(
            "SELECT project_id, sha256 FROM requirement_versions WHERE id = ? AND frozen = 1",
            (requirement_version_id,),
        ).fetchone()
        if row is None:
            raise FrozenRequirementNotFound(requirement_version_id)
        return FrozenRequirement(requirement_version_id, row[0], row[1])

    def get(self, task_id: str) -> Task:
        row = self.connection.execute("SELECT state FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise TaskNotFound(task_id)
        return Task(id=task_id, state=TaskState(row[0]))

    def requirement_is_frozen(self, task_id: str) -> bool:
        row = self.connection.execute(
            """
            SELECT requirement_versions.frozen
            FROM tasks
            JOIN requirement_versions ON requirement_versions.id = tasks.requirement_version_id
            WHERE tasks.id = ?
            """,
            (task_id,),
        ).fetchone()
        return row is not None and row[0] == 1

    def update_state(self, task: Task) -> None:
        result = self.connection.execute(
            "UPDATE tasks SET state = ? WHERE id = ? AND lease_owner IS NULL",
            (task.state, task.id),
        )
        if not result.rowcount:
            raise InvalidTransition(f"Task {task.id} requires a fenced worker command")

    def record_state_change(
        self, before: Task, after: Task, actor: str, *, reason: TaskReason | None = None,
    ) -> None:
        values = (after.id, before.state, after.state, actor)
        payload: dict[str, object] = {
            "task_id": after.id,
            "from_state": before.state,
            "to_state": after.state,
            "actor": actor,
        }
        if reason is None:
            self.connection.execute(
                "INSERT INTO audit_events (task_id, from_state, to_state, actor) VALUES (?, ?, ?, ?)",
                values,
            )
        else:
            self.connection.execute(
                "INSERT INTO audit_events (task_id, from_state, to_state, actor, outcome, output) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (*values, reason.code, reason.detail),
            )
            payload["reason"] = {"code": reason.code, "detail": reason.detail}
        self.connection.execute(
            "INSERT INTO outbox (event_type, payload_json) VALUES (?, ?)",
            ("task.state_changed", json.dumps(payload)),
        )
