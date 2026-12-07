"""SQLite and CAS persistence for the No-AI slice."""

import json
import sqlite3
from typing import cast

from aeroforge.application.artifacts import ArtifactCAS, ArtifactRevision, ArtifactService, RevisionNotFound
from aeroforge.application.knowledge import KnowledgeService
from aeroforge.application.slice import Quote, Requirement, Verification, Workflow, sha256
from aeroforge.application.tasks import TaskService
from aeroforge.domain.artifact import ArtifactManifest, IntegrityError
from aeroforge.domain.knowledge import Citation, CitationError
from aeroforge.domain.task import TaskState
from aeroforge.infrastructure.db import write_transaction
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.knowledge import SqliteKnowledgeRepository
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository


class SqliteSlice:
    def __init__(self, connection: sqlite3.Connection, cas: ArtifactCAS, project: str) -> None:
        self.connection = connection
        self.cas = cas
        self.project = project
        self.knowledge = KnowledgeService(SqliteKnowledgeRepository(connection), cas)
        self.artifacts = ArtifactService(SqliteArtifactRepository(connection), cas)
        self.tasks = SqliteTaskRepository(connection)

    @property
    def workflow_id(self) -> str:
        return f"{self.project}:workflow"

    @property
    def requirement_id(self) -> str:
        return f"{self.project}:frozen-requirement"

    def initialize(self, workflow_hash: str) -> None:
        with write_transaction(self.connection):
            self.connection.execute("INSERT OR IGNORE INTO projects (id) VALUES (?)", (self.project,))
            self.connection.execute("INSERT OR IGNORE INTO slice_runs (project_id) VALUES (?)", (self.project,))
            self.freeze(self.connection, self.workflow_id, workflow_hash)

    def schedule(self, step: str) -> None:
        task_id = f"{self.project}:{step}"
        requirement = self.workflow_id if step in ("ingest", "answer", "requirement") else self.requirement_id
        with write_transaction(self.connection):
            self.connection.execute(
                """INSERT OR IGNORE INTO tasks (id, project_id, requirement_version_id, idempotency_key)
                   VALUES (?, ?, ?, ?)""",
                (task_id, self.project, requirement, task_id),
            )
        if self.tasks.get(task_id).state is TaskState.DRAFT:
            TaskService(self.tasks).change_state(task_id, TaskState.READY, "slice")

    def freeze(self, connection: sqlite3.Connection, requirement_id: str, digest: str) -> None:
        connection.execute(
            """INSERT OR IGNORE INTO requirement_versions (id, project_id, frozen, sha256)
               VALUES (?, ?, 1, ?)""",
            (requirement_id, self.project, digest),
        )

    def read_blob(self, digest: str) -> bytes:
        content = self.cas.get(digest)
        if sha256(content) != digest:
            raise IntegrityError(f"CAS content does not match {digest}")
        return content

    def _load_frozen(self, requirement_id: str) -> tuple[str, bytes]:
        row = self.connection.execute(
            "SELECT sha256 FROM requirement_versions WHERE id = ? AND frozen = 1",
            (requirement_id,),
        ).fetchone()
        if row is None:
            raise LookupError(f"Frozen requirement missing: {requirement_id}")
        return row[0], self.read_blob(row[0])

    def load_workflow(self) -> tuple[str, Workflow]:
        digest, content = self._load_frozen(self.workflow_id)
        return digest, cast(Workflow, json.loads(content))

    def load_requirement(self) -> tuple[str, Requirement]:
        digest, content = self._load_frozen(self.requirement_id)
        return digest, cast(Requirement, json.loads(content))

    def load_answer(self) -> tuple[str, list[Quote]]:
        row = self.connection.execute(
            "SELECT answer_sha256 FROM slice_runs WHERE project_id = ?", (self.project,),
        ).fetchone()
        if row is None or row[0] is None:
            raise LookupError("Persisted answer is missing")
        return row[0], cast(list[Quote], json.loads(self.read_blob(row[0])))

    def load_verification(self) -> Verification:
        row = self.connection.execute(
            "SELECT verification_json FROM slice_runs WHERE project_id = ?", (self.project,),
        ).fetchone()
        if row is None or row[0] is None:
            raise LookupError("Persisted verification is missing")
        data = json.loads(row[0])
        return Verification(data["verdict"], tuple(data["findings"]))

    def source_versions(self, documents: dict[str, str]) -> tuple[list[str], int]:
        versions: list[str] = []
        chunks = 0
        for uri, digest in documents.items():
            row = self.connection.execute(
                """SELECT v.source_version_id, COUNT(c.chunk_id)
                   FROM sources s JOIN source_versions v USING (source_id)
                   LEFT JOIN chunks c USING (source_version_id)
                   WHERE s.uri = ? AND v.content_sha256 = ? AND s.trust_tier = 'official'
                   GROUP BY v.source_version_id""",
                (uri, digest),
            ).fetchone()
            if row is None:
                raise LookupError(f"Trusted source version missing: {uri}")
            versions.append(row[0])
            chunks += row[1]
        return versions, chunks

    def resolve(self, quote: Quote) -> Citation:
        row = self.connection.execute(
            """SELECT source_version_id, chunk_id FROM sources
               JOIN source_versions USING (source_id)
               JOIN chunks USING (source_version_id)
               WHERE uri = ? AND content_sha256 = ? AND ordinal = ? AND trust_tier = 'official'""",
            (quote["uri"], quote["sha256"], quote["ordinal"]),
        ).fetchone()
        if row is None:
            raise CitationError("Cited version or chunk is missing")
        citation = Citation(
            row[0], row[1], quote["sha256"], quote["start_char"], quote["end_char"], quote["quote"],
        )
        self.knowledge.resolve_citation(citation)
        return citation

    def artifact(self, name: str) -> ArtifactRevision:
        row = self.connection.execute(
            "SELECT artifact_id FROM artifacts WHERE project_id = ? AND logical_name = ?", (self.project, name),
        ).fetchone()
        if row is None:
            raise RevisionNotFound(name)
        return self.artifacts.repository.get(row[0], 1)

    def read_artifact(self, revision: ArtifactRevision) -> bytes:
        if revision.status != "FINALIZED":
            raise IntegrityError("Artifact revision is not finalized")
        self.artifacts.verify_revision(revision.artifact_id, revision.revision)
        return self.read_blob(revision.content_sha256)

    def finalize_artifact(self, name: str, task_id: str, content: bytes, inputs: list[str]) -> None:
        try:
            revision = self.artifact(name)
        except RevisionNotFound:
            manifest = ArtifactManifest(
                schema_version=1, content_sha256=sha256(content), producer_task=task_id,
                input_artifact_hashes=inputs, tool_versions={"aeroforge-slice": "1"},
                model_revision=None, created_at="1970-01-01T00:00:00Z",
            )
            revision = self.artifacts.create_revision(
                content, manifest, project_id=self.project, logical_name=name,
            )
        if revision.status == "DRAFT":
            self.artifacts.finalize(revision.artifact_id, revision.revision)
