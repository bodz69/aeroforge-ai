"""Fenced worker commands backed by SQLite."""

import math
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from time import time

from aeroforge.application.artifacts import ArtifactCAS
from aeroforge.application.tasks import TaskKind, TaskReason
from aeroforge.application.uav_finalization import verification_failure
from aeroforge.domain.task import (
    InvalidTransition,
    Lease,
    RecordedEffect,
    StaleLease,
    Task,
    TaskState,
    transition,
)
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository

_UAV_KEY = f"orchestrator:{TaskKind.UAV_EXPERIMENT}:"
_CANCELLABLE = frozenset({
    TaskState.DRAFT,
    TaskState.READY,
    TaskState.LEASED,
    TaskState.RUNNING,
    TaskState.VERIFYING,
    TaskState.WAITING_APPROVAL,
    TaskState.RETRY_WAIT,
    TaskState.INTERRUPTED,
})


def _timestamp(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, UTC).replace(tzinfo=None).isoformat(" ", "microseconds")


@dataclass(frozen=True, slots=True)
class _Execution:
    state: TaskState
    attempt: int
    max_attempts: int
    cancel_requested: bool


class SqliteWorkerQueue(SqliteTaskRepository):
    def __init__(self, connection: sqlite3.Connection, clock: Callable[[], float] = time) -> None:
        super().__init__(connection)
        self.clock = clock

    def claim_next(self, worker_id: str, lease_s: float) -> Lease | None:
        if not worker_id or not math.isfinite(lease_s) or lease_s <= 0:
            raise ValueError("A worker ID and positive finite lease duration are required")
        with self.transaction():
            now = self.clock()
            candidate = self.connection.execute(
                """
                SELECT tasks.id, tasks.fencing_token, tasks.attempt
                FROM tasks
                JOIN requirement_versions ON requirement_versions.id = tasks.requirement_version_id
                WHERE tasks.state = 'READY' AND tasks.available_at <= ?
                    AND tasks.cancel_requested = 0 AND tasks.quarantined = 0
                    AND requirement_versions.frozen = 1
                ORDER BY tasks.rowid LIMIT 1
                """,
                (now,),
            ).fetchone()
            if candidate is None:
                return None
            task_id, token, attempt = candidate
            lease = Lease(task_id, token + 1, worker_id, lease_s)
            self.connection.execute(
                """
                UPDATE tasks SET lease_owner = ?, lease_until = ?, fencing_token = ?, attempt = ?
                WHERE id = ?
                """,
                (worker_id, _timestamp(now + lease_s), lease.token, attempt + 1, task_id),
            )
            self.connection.execute(
                "INSERT INTO task_attempts (task_id, attempt, started_at) VALUES (?, ?, ?)",
                (task_id, attempt + 1, _timestamp(now)),
            )
            self._move(Task(task_id, TaskState.READY), TaskState.LEASED, worker_id)
            return lease

    def heartbeat(self, lease: Lease) -> bool:
        """Renew the lease and report whether cancellation has been requested."""
        with self.transaction():
            now = self.clock()
            row = self._fenced(lease.task_id, lease.token, now, lease.worker_id)
            self.connection.execute(
                "UPDATE tasks SET lease_until = MAX(lease_until, ?) WHERE id = ?",
                (_timestamp(now + lease.duration_s), lease.task_id),
            )
            return row.cancel_requested

    def start(self, lease: Lease) -> Task:
        with self.transaction():
            row = self._fenced(lease.task_id, lease.token, self.clock(), lease.worker_id)
            return self._move(Task(lease.task_id, row.state), TaskState.RUNNING, lease.worker_id)

    def require_running(self, lease: Lease) -> None:
        """Fence a publication inside the transaction that writes it."""
        row = self._fenced(lease.task_id, lease.token, self.clock(), lease.worker_id)
        if row.state is not TaskState.RUNNING or row.cancel_requested:
            raise InterruptedError(f"Task {lease.task_id} is no longer running")

    def complete(self, lease: Lease) -> Task:
        return self.finish(lease)

    def finish(
        self, lease: Lease, error: str | None = None, *, resource_busy: bool = False,
        terminal_failure: TaskReason | None = None,
    ) -> Task:
        with self.transaction():
            now = self.clock()
            row = self._fenced(lease.task_id, lease.token, now, lease.worker_id)
            task = Task(lease.task_id, row.state)
            if task.state is TaskState.CANCELLING:
                target = TaskState.CANCELLED
            elif terminal_failure is not None:
                target = TaskState.FAILED
            elif error is None:
                target = TaskState.VERIFYING
            elif row.attempt >= row.max_attempts and not resource_busy:
                target = TaskState.DEAD_LETTER
            else:
                target = TaskState.RETRY_WAIT
            reason = terminal_failure if target is TaskState.FAILED else None
            result = self._move(task, target, lease.worker_id, reason=reason)
            if reason is not None:
                self.connection.execute("UPDATE tasks SET last_error = ? WHERE id = ?", (reason.detail, task.id))
            elif error is not None and target is not TaskState.CANCELLED:
                delay = 1 if resource_busy else min(2 ** min(row.attempt - 1, 12), 3600)
                self.connection.execute(
                    "UPDATE tasks SET available_at = ?, last_error = ? WHERE id = ?",
                    (now + delay if target is TaskState.RETRY_WAIT else now, error, task.id),
                )
            self._release(task.id, now)
            return result

    def finalize_uav_verification(self, task_id: str, cas: ArtifactCAS, *, token: int | None = None) -> bool:
        """Resolve a released UAV attempt once, using its finalized CAS artifacts."""
        with self.transaction():
            row = self.connection.execute(
                """SELECT project_id, fencing_token FROM tasks
                   WHERE id = ? AND state = 'VERIFYING' AND attempt > 0 AND lease_owner IS NULL
                   AND idempotency_key = ? || id""",
                (task_id, _UAV_KEY),
            ).fetchone()
            if row is None or (token is not None and row[1] != token):
                return False
            project, current_token = row
            artifacts = SqliteArtifactRepository(self.connection)
            reason = verification_failure(
                cas,
                artifacts.latest_finalized_digest(project, f"{task_id}/result.json"),
                artifacts.latest_finalized_digest(project, f"{task_id}/verification.json"),
                current_token,
            )
            target = TaskState.COMPLETED if reason is None else TaskState.FAILED
            self._move(Task(task_id, TaskState.VERIFYING), target, "uav-finalizer", reason=reason)
            self.connection.execute(
                "UPDATE tasks SET last_error = ? WHERE id = ?", (reason.detail if reason else None, task_id),
            )
            return True

    def finalize_pending_uav_verifications(self, cas: ArtifactCAS) -> int:
        rows = self.connection.execute(
            """SELECT id FROM tasks WHERE state = 'VERIFYING' AND attempt > 0 AND lease_owner IS NULL
               AND idempotency_key = ? || id ORDER BY rowid""",
            (_UAV_KEY,),
        ).fetchall()
        return sum(self.finalize_uav_verification(task_id, cas) for (task_id,) in rows)

    def interrupt(self, lease: Lease) -> Task:
        """Release a lease during worker shutdown."""
        with self.transaction():
            now = self.clock()
            row = self._fenced(lease.task_id, lease.token, now, lease.worker_id)
            task = Task(lease.task_id, row.state)
            target = {
                TaskState.LEASED: TaskState.READY,
                TaskState.CANCELLING: TaskState.CANCELLED,
            }.get(task.state, TaskState.INTERRUPTED)
            result = self._move(task, target, lease.worker_id)
            self._release(task.id, now)
            return result

    def request_cancel(self, task_id: str) -> Task:
        with self.transaction():
            task = self.get(task_id)
            if task.state not in _CANCELLABLE:
                return task
            (owner,) = self.connection.execute(
                "SELECT lease_owner FROM tasks WHERE id = ?", (task_id,),
            ).fetchone()
            self.connection.execute("UPDATE tasks SET cancel_requested = 1 WHERE id = ?", (task_id,))
            cancelling = self._move(task, TaskState.CANCELLING, "cancel")
            if task.state is TaskState.RUNNING and owner is not None:
                return cancelling
            result = self._move(cancelling, TaskState.CANCELLED, "cancel")
            if task.state is TaskState.LEASED:
                self._release(task_id, self.clock())
            return result

    def reap_expired(
        self, now: float | datetime | None = None, *, resume_retryable: bool = True,
    ) -> int:
        with self.transaction():
            if now is None:
                now = self.clock()
            elif isinstance(now, datetime):
                if now.tzinfo is None:
                    now = now.replace(tzinfo=UTC)
                now = now.timestamp()
            rows = self.connection.execute(
                """
                SELECT id, state, attempt, max_attempts
                FROM tasks
                WHERE (state IN ('LEASED', 'RUNNING', 'CANCELLING')
                       AND lease_owner IS NOT NULL AND lease_owner != '' AND lease_until <= ?)
                    OR (? AND quarantined = 0 AND
                        ((state = 'RETRY_WAIT' AND available_at <= ?) OR state = 'INTERRUPTED'))
                ORDER BY rowid
                """,
                (_timestamp(now), resume_retryable, now),
            ).fetchall()
            for task_id, state, attempt, max_attempts in rows:
                task = Task(task_id, TaskState(state))
                if task.state in {TaskState.LEASED, TaskState.RUNNING, TaskState.CANCELLING}:
                    self._release(task_id, now)
                if task.state is TaskState.RUNNING:
                    task = self._move(task, TaskState.INTERRUPTED, "reaper")
                    if not resume_retryable:
                        continue
                target = TaskState.READY
                if task.state is TaskState.CANCELLING:
                    target = TaskState.CANCELLED
                elif task.state is TaskState.INTERRUPTED and attempt >= max_attempts:
                    target = TaskState.FAILED
                self._move(task, target, "reaper")
            return len(rows)

    def quarantine_inconsistent(self) -> int:
        with self.transaction():
            rows = self.connection.execute(
                """
                SELECT id FROM tasks WHERE state = 'RUNNING'
                    AND (lease_owner IS NULL OR lease_owner = '' OR lease_until IS NULL)
                """,
            ).fetchall()
            now = self.clock()
            for (task_id,) in rows:
                self._move(Task(task_id, TaskState.RUNNING), TaskState.INTERRUPTED, "startup-quarantine")
                self._release(task_id, now)
                self.connection.execute("UPDATE tasks SET quarantined = 1 WHERE id = ?", (task_id,))
            return len(rows)

    def record_effect(
        self,
        task_id: str,
        idempotency_key: str,
        token: int,
        *,
        apply: Callable[[sqlite3.Connection], None] | None = None,
    ) -> RecordedEffect:
        """Register an effect, optionally applying local SQLite writes in the same transaction."""
        with self.transaction():
            row = self._fenced(task_id, token, self.clock())
            existing = self.connection.execute(
                "SELECT fencing_token FROM task_effects WHERE task_id = ? AND idempotency_key = ?",
                (task_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                return RecordedEffect(task_id, idempotency_key, existing[0])
            if row.state is not TaskState.RUNNING:
                raise InvalidTransition(f"Task {task_id} must be running to record an effect")
            self.connection.execute(
                "INSERT INTO task_effects (task_id, idempotency_key, fencing_token) VALUES (?, ?, ?)",
                (task_id, idempotency_key, token),
            )
            if apply is not None:
                apply(self.connection)
            return RecordedEffect(task_id, idempotency_key, token)

    def _fenced(self, task_id: str, token: int, now: float, worker_id: str | None = None) -> _Execution:
        row = self.connection.execute(
            """
            SELECT state, attempt, max_attempts, cancel_requested, lease_owner, fencing_token, lease_until
            FROM tasks WHERE id = ?
            """,
            (task_id,),
        ).fetchone()
        if row is None:
            raise StaleLease(f"Task {task_id} no longer holds lease {token}")
        state, attempt, max_attempts, cancel_requested, owner, current_token, expiry = row
        if (
            token != current_token or owner is None or (worker_id is not None and owner != worker_id)
            or expiry is None or expiry <= _timestamp(now)
        ):
            raise StaleLease(f"Task {task_id} no longer holds lease {token}")
        return _Execution(TaskState(state), attempt, max_attempts, bool(cancel_requested))

    def _move(self, before: Task, target: TaskState, actor: str, *, reason: TaskReason | None = None) -> Task:
        if target is TaskState.CANCELLING and before.state in _CANCELLABLE:
            after = Task(before.id, target)
        else:
            after = transition(before, target)
        self.connection.execute("UPDATE tasks SET state = ? WHERE id = ?", (after.state, after.id))
        self.record_state_change(before, after, actor, reason=reason)
        return after

    def _release(self, task_id: str, now: float) -> None:
        self.connection.execute(
            """
            UPDATE task_attempts SET finished_at = ?
            WHERE task_id = ? AND attempt = (SELECT attempt FROM tasks WHERE id = ?)
                AND finished_at IS NULL
            """,
            (_timestamp(now), task_id, task_id),
        )
        self.connection.execute(
            "UPDATE tasks SET lease_owner = NULL, lease_until = NULL WHERE id = ?", (task_id,),
        )
