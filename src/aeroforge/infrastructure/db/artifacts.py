"""SQLite persistence for artifact identities and revisions."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import uuid4

from aeroforge.application.artifacts import ArtifactRevision, FinalizedRevisionError, RevisionNotFound
from aeroforge.infrastructure.db import write_transaction


class SqliteArtifactRepository:
    def __init__(
        self, connection: sqlite3.Connection, *, write_guard: Callable[[], None] | None = None,
    ) -> None:
        self.connection = connection
        self.write_guard = write_guard

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with write_transaction(self.connection):
            if self.write_guard is not None:
                self.write_guard()
            yield

    def latest_finalized_digest(self, project_id: str, logical_name: str) -> str | None:
        row = self.connection.execute(
            """SELECT r.content_sha256 FROM artifacts a
               JOIN artifact_revisions r USING (artifact_id)
               WHERE a.project_id = ? AND a.logical_name = ? AND r.status = 'FINALIZED'
               ORDER BY r.revision DESC LIMIT 1""",
            (project_id, logical_name),
        ).fetchone()
        return row[0] if row is not None else None

    def create(
        self, project_id: str, logical_name: str, content_sha256: str,
        manifest_sha256: str, manifest_json: str,
    ) -> ArtifactRevision:
        row = self.connection.execute(
            "SELECT artifact_id FROM artifacts WHERE project_id = ? AND logical_name = ?",
            (project_id, logical_name),
        ).fetchone()
        if row is None:
            artifact_id = str(uuid4())
            self.connection.execute(
                "INSERT INTO artifacts (artifact_id, logical_name, project_id) VALUES (?, ?, ?)",
                (artifact_id, logical_name, project_id),
            )
        else:
            (artifact_id,) = row

        (revision,) = self.connection.execute(
            "SELECT COALESCE(MAX(revision), 0) + 1 FROM artifact_revisions WHERE artifact_id = ?",
            (artifact_id,),
        ).fetchone()
        self.connection.execute(
            """
            INSERT INTO artifact_revisions
                (artifact_id, revision, content_sha256, manifest_sha256, manifest_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (artifact_id, revision, content_sha256, manifest_sha256, manifest_json),
        )
        return ArtifactRevision(artifact_id, revision, content_sha256, manifest_sha256, manifest_json, "DRAFT")

    def get(self, artifact_id: str, revision: int) -> ArtifactRevision:
        row = self.connection.execute(
            """
            SELECT content_sha256, manifest_sha256, manifest_json, status
            FROM artifact_revisions WHERE artifact_id = ? AND revision = ?
            """,
            (artifact_id, revision),
        ).fetchone()
        if row is None:
            raise RevisionNotFound(f"Artifact {artifact_id} revision {revision} does not exist")
        return ArtifactRevision(artifact_id, revision, *row)

    def mark_finalized(self, artifact_id: str, revision: int) -> None:
        result = self.connection.execute(
            """
            UPDATE artifact_revisions SET status = 'FINALIZED'
            WHERE artifact_id = ? AND revision = ? AND status = 'DRAFT'
            """,
            (artifact_id, revision),
        )
        if not result.rowcount:
            self.get(artifact_id, revision)
            raise FinalizedRevisionError(f"Artifact {artifact_id} revision {revision} is finalized")
