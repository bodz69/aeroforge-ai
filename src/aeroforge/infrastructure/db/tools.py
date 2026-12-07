"""SQLite tool ACLs, approvals, quota reservations, and audit events."""

import sqlite3
from contextlib import AbstractContextManager

from aeroforge.domain.tools import ToolRequest
from aeroforge.infrastructure.db import write_transaction


def _audit_text(value: object) -> str:
    # Invalid requests still need an audit row. Arguments stay out of the audit metadata.
    return value[:512].encode("utf-8", "replace").decode("utf-8") if isinstance(value, str) else ""


class SqliteToolStore:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def transaction(self) -> AbstractContextManager[None]:
        return write_transaction(self.connection)

    def can_access(self, request: ToolRequest) -> bool:
        return self.connection.execute(
            """SELECT 1 FROM tasks
            JOIN project_tool_acl USING (project_id)
            WHERE tasks.id = ? AND project_id = ? AND role = ?""",
            (request.task_id, request.project_id, request.role),
        ).fetchone() is not None

    def execution(self, request: ToolRequest) -> tuple[str, str, str | None] | None:
        row = self.connection.execute(
            """SELECT request_sha256, outcome, output FROM audit_events
            WHERE requested_task_id = ? AND idempotency_key = ? AND execution_reserved = 1""",
            (request.task_id, request.idempotency_key),
        ).fetchone()
        return (row[0], row[1], row[2]) if row is not None else None

    def execution_count(self, request: ToolRequest) -> int:
        (count,) = self.connection.execute(
            """SELECT COUNT(*) FROM audit_events
            WHERE requested_task_id = ? AND tool = ? AND execution_reserved = 1""",
            (request.task_id, request.tool),
        ).fetchone()
        return int(count)

    def approval_expiry(self, request: ToolRequest, request_sha256: str) -> str | None:
        row = self.connection.execute(
            """SELECT expires_at FROM approvals
            WHERE project_id = ? AND task_id = ? AND tool = ? AND request_sha256 = ?""",
            (request.project_id, request.task_id, request.tool, request_sha256),
        ).fetchone()
        return str(row[0]) if row is not None else None

    def audit(
        self, request: ToolRequest, policy_sha256: str, request_sha256: str | None,
        outcome: str, output: str | None = None, *, reserve: bool = False,
    ) -> int:
        task_id = _audit_text(request.task_id)
        project = _audit_text(request.project_id)
        cursor = self.connection.execute(
            """INSERT INTO audit_events (
                task_id, actor, event_type, project_id, requested_task_id, tool, idempotency_key,
                request_sha256, policy_sha256, execution_reserved, outcome, output
            ) VALUES (
                (SELECT id FROM tasks WHERE id = ? AND project_id = ?),
                ?, 'tool.call', ?, ?, ?, ?, ?, ?, ?, ?, ?
            )""",
            (task_id, project, _audit_text(request.role), project, task_id, _audit_text(request.tool),
             _audit_text(request.idempotency_key), request_sha256, policy_sha256, reserve, outcome, output),
        )
        if cursor.lastrowid is None:
            raise RuntimeError("Tool audit insert did not return an ID")
        return cursor.lastrowid

    def finish(self, audit_id: int, outcome: str, output: str | None) -> None:
        cursor = self.connection.execute(
            """UPDATE audit_events SET outcome = ?, output = ?
            WHERE id = ? AND execution_reserved = 1 AND outcome = 'PENDING'""",
            (outcome, output, audit_id),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Tool audit reservation is missing")
