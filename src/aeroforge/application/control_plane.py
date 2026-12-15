"""Read models and commands for the local control plane."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import AbstractContextManager
from io import BufferedIOBase
from math import isfinite
from typing import Protocol
from uuid import uuid4

from aeroforge.application.artifacts import ArtifactCAS, ArtifactRepository, RevisionNotFound
from aeroforge.application.tasks import TaskDefinition, TaskKind, TaskNotFound, TaskService
from aeroforge.application.uav_admission import RejectionCode
from aeroforge.application.uav_pipeline import experiment_run_id
from aeroforge.domain.task import InvalidTransition, Task, TaskState

_UAV_KEY = "orchestrator:uav_experiment:"


class ContentTooLarge(ValueError):
    """The requested object exceeds the text preview limit."""


class ReadableCAS(ArtifactCAS, Protocol):
    def open_object(self, content_sha256: str) -> AbstractContextManager[BufferedIOBase]: ...


def artifact_text(
    repository: ArtifactRepository, cas: ReadableCAS, artifact_id: str, revision: int, limit: int,
) -> str:
    record = repository.get(artifact_id, revision)
    with cas.open_object(record.content_sha256) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ContentTooLarge
    return data.decode("utf-8")


def experiment_artifacts(
    db: sqlite3.Connection, cas: ArtifactCAS, task_id: str,
) -> tuple[str | None, dict[str, str]]:
    """Prefer the finished attempt's artifact set over individual revisions from retries."""
    files = dict(db.execute(
        """SELECT a.logical_name, r.content_sha256
           FROM tasks t JOIN artifacts a ON a.project_id = t.project_id
           JOIN artifact_revisions r ON r.artifact_id = a.artifact_id
           WHERE t.id = ? AND a.logical_name IN (?, ?, ?, ?) AND r.status = 'FINALIZED'
           ORDER BY r.revision""",
        (task_id, f"{task_id}/contract.json", f"{task_id}/verification.json",
         f"{task_id}/evidence/telemetry.jsonl", f"{task_id}/result.json"),
    ))
    result_hash = files.get(f"{task_id}/result.json")
    if result_hash:
        attempt = json.loads(cas.get(result_hash))
        admission = attempt["admission"]
        hashes = attempt["artifact_hashes"]
    else:
        prefix = f"{task_id}/"
        hashes = {name.removeprefix(prefix): digest for name, digest in files.items()}
        rejection = db.execute(
            """SELECT outcome FROM audit_events WHERE task_id = ? AND outcome IS NOT NULL
               ORDER BY id DESC LIMIT 1""", (task_id,),
        ).fetchone()
        admission = None
        if rejection and rejection[0] in {code.value for code in RejectionCode}:
            admission = "REJECTED"
            hashes = {}
        elif "contract.json" in hashes:
            admission = "ADMITTED"
    return admission, hashes


class ControlPlane:
    def __init__(self, db: sqlite3.Connection, tasks: TaskService, cas: ReadableCAS) -> None:
        self.db = db
        self.tasks = tasks
        self.cas = cas

    def _rows(self, sql: str, *args: object) -> list[dict[str, object]]:
        cursor = self.db.execute(sql, args)
        fields = [column[0] for column in cursor.description]
        return [dict(zip(fields, row, strict=True)) for row in cursor]

    def list_tasks(self, state: TaskState | None, limit: int) -> list[dict[str, object]]:
        return self._rows(
            """SELECT id, project_id, requirement_version_id, state, attempt, last_error
               FROM tasks WHERE (? IS NULL OR state = ?) ORDER BY rowid DESC LIMIT ?""",
            state, state, limit,
        )

    def task(self, task_id: str) -> dict[str, object]:
        rows = self._rows(
            """SELECT id, project_id, requirement_version_id, state, attempt, last_error
               FROM tasks WHERE id = ?""", task_id,
        )
        if not rows:
            raise TaskNotFound(task_id)
        return {
            **rows[0],
            "attempts": self._rows(
                """SELECT attempt, started_at, finished_at FROM task_attempts
                   WHERE task_id = ? ORDER BY attempt""", task_id,
            ),
            "audit_events": self._rows(
                """SELECT id, event_type, from_state, to_state, actor, created_at, outcome, output, tool
                   FROM audit_events WHERE task_id = ? OR requested_task_id = ? ORDER BY id""",
                task_id, task_id,
            ),
        }

    def cancel(self, task_id: str, request_cancel: Callable[[str], Task]) -> Task:
        self.tasks.repository.get(task_id)
        return request_cancel(task_id)

    def revisions(self, artifact_id: str) -> list[dict[str, object]]:
        rows = self._rows(
            """SELECT artifact_id, revision, content_sha256, manifest_sha256, manifest_json, status
               FROM artifact_revisions WHERE artifact_id = ? ORDER BY revision""", artifact_id,
        )
        if not rows:
            raise RevisionNotFound(artifact_id)
        return rows

    def pending_user_experiment(self) -> tuple[str, str] | None:
        """Use the original enqueue actor, even after a worker has retried a task."""
        row = self.db.execute(
            """SELECT t.id, r.sha256 FROM tasks t
               JOIN requirement_versions r ON r.id = t.requirement_version_id
               WHERE t.idempotency_key = ? || t.id AND t.state IN ('READY', 'LEASED', 'RUNNING')
               AND NOT EXISTS (
                   SELECT 1 FROM audit_events a WHERE a.task_id = t.id AND a.from_state = 'DRAFT'
                   AND a.to_state = 'READY' AND a.actor = 'learner'
               ) ORDER BY t.rowid LIMIT 1""", (_UAV_KEY,),
        ).fetchone()
        if row is None:
            return None
        return row[0], json.loads(self.cas.get(row[1]))["goal"]

    def enqueue_experiment(
        self, goal: str, profile: str, actor: str, *, on_enqueue: Callable[[str], None] | None = None,
    ) -> str:
        """Run optional bookkeeping in the same transaction that publishes the task."""
        task_id = uuid4().hex
        requirement_id = f"uav-{task_id}"
        content = json.dumps({"goal": goal, "profile": profile}, ensure_ascii=True).encode()
        digest = self.cas.put(content).name
        def prepare() -> None:
            if on_enqueue is not None:
                on_enqueue(task_id)
            self.db.execute("INSERT OR IGNORE INTO projects (id) VALUES ('uav')")
            self.db.execute(
                """INSERT INTO requirement_versions (id, project_id, frozen, sha256)
                   VALUES (?, 'uav', 1, ?)""", (requirement_id, digest),
            )
        definition = TaskDefinition(task_id, "uav", requirement_id, TaskKind.UAV_EXPERIMENT)
        self.tasks.enqueue(definition, actor, prepare=prepare)
        return task_id

    def experiment_input(self, task_id: str) -> tuple[TaskDefinition, str, str]:
        row = self.db.execute(
            """SELECT t.project_id, t.requirement_version_id, r.sha256
               FROM tasks t JOIN requirement_versions r ON r.id = t.requirement_version_id
               WHERE t.id = ? AND t.idempotency_key = ? AND r.frozen = 1""",
            (task_id, _UAV_KEY + task_id),
        ).fetchone()
        if row is None:
            raise TaskNotFound(task_id)
        project, requirement, digest = row
        data = json.loads(self.cas.get(digest))
        return TaskDefinition(task_id, project, requirement, TaskKind.UAV_EXPERIMENT), data["goal"], data["profile"]

    def experiments(self) -> list[dict[str, object]]:
        rows = self.db.execute(
            """SELECT id, state FROM tasks
               WHERE idempotency_key = ? || id ORDER BY rowid DESC""", (_UAV_KEY,),
        )
        return [self._experiment(task_id, state, detail=False) for task_id, state in rows]

    def experiment(self, task_id: str, *, detail: bool = True) -> dict[str, object]:
        row = self.db.execute(
            "SELECT state FROM tasks WHERE id = ? AND idempotency_key = ?",
            (task_id, _UAV_KEY + task_id),
        ).fetchone()
        if row is None:
            raise TaskNotFound(task_id)
        return self._experiment(task_id, row[0], detail=detail)

    def _experiment(self, task_id: str, state: str, *, detail: bool) -> dict[str, object]:
        admission, hashes = experiment_artifacts(self.db, self.cas, task_id)
        contract = hashes.get("contract.json")
        verification_hash = hashes.get("verification.json")
        verification = json.loads(self.cas.get(verification_hash)) if verification_hash else {}
        result = {
            "task_id": task_id, "state": state, "run_id": experiment_run_id(task_id),
            "admission": admission, "verdict": verification.get("verdict"),
        }
        if detail:
            telemetry = hashes.get("evidence/telemetry.jsonl")
            result.update(
                contract=json.loads(self.cas.get(contract)) if contract else None,
                verification_checks=verification.get("checks", []),
                telemetry=self._telemetry(telemetry) if telemetry else [],
            )
        return result

    def _telemetry(self, digest: str) -> list[dict[str, float | None]]:
        with self.cas.open_object(digest) as stream:
            count = sum(1 for line in stream if line.strip())
            size = min(count, 500)
            indices = {index * (count - 1) // max(1, size - 1) for index in range(size)}
            stream.seek(0)
            rows = (line for line in stream if line.strip())
            points = []
            for index, line in enumerate(rows):
                if index in indices:
                    row = json.loads(line)
                    points.append({field: _coordinate(row.get(field)) for field in ("t", "north", "east", "rel_alt")})
            return points

    def decide_approval(self, approval_id: int, decision: str, actor: str) -> dict[str, object]:
        """Decide the exact tool request recorded by the gateway."""
        with self.tasks.repository.transaction():
            request = self.db.execute(
                """SELECT project_id, requested_task_id, tool, request_sha256
                   FROM audit_events WHERE id = ? AND event_type = 'tool.call'
                   AND outcome IN ('APPROVAL_REQUIRED', 'APPROVAL_EXPIRED')""",
                (approval_id,),
            ).fetchone()
            if request is None:
                raise TaskNotFound(str(approval_id))
            if self.db.execute(
                """SELECT 1 FROM outbox WHERE event_type = 'tool.approval_decided'
                   AND json_extract(payload_json, '$.approval_id') = ?""", (approval_id,),
            ).fetchone():
                raise InvalidTransition("Approval has already been decided")
            if decision == "APPROVE":
                self.db.execute(
                    """INSERT INTO approvals (project_id, task_id, tool, request_sha256, expires_at)
                       VALUES (?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '+15 minutes'))
                       ON CONFLICT(project_id, task_id, tool, request_sha256)
                       DO UPDATE SET expires_at = excluded.expires_at""", request,
                )
            result = {"approval_id": approval_id, "decision": decision, "approver": actor}
            self.db.execute(
                "INSERT INTO outbox (event_type, payload_json) VALUES ('tool.approval_decided', ?)",
                (json.dumps(result),),
            )
        return result


def _coordinate(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) else None
