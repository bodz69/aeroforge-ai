"""Create, finalize, verify, and compare artifact revisions."""

import hashlib
import json
import os
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from difflib import unified_diff
from io import StringIO
from pathlib import Path
from typing import Literal, Protocol

from aeroforge.domain.artifact import ArtifactManifest, IntegrityError

RevisionStatus = Literal["DRAFT", "FINALIZED"]


@dataclass(frozen=True)
class ArtifactRevision:
    artifact_id: str
    revision: int
    content_sha256: str
    manifest_sha256: str
    manifest_json: str
    status: RevisionStatus


class RevisionNotFound(LookupError):
    """No revision exists for the requested artifact and revision number."""


class FinalizedRevisionError(ValueError):
    """The requested change targets a finalized revision."""


class ArtifactCAS(Protocol):
    def put(self, content: bytes | str | os.PathLike[str]) -> Path: ...

    def get(self, content_sha256: str) -> bytes: ...

    def verify(self, content_sha256: str) -> None: ...


class ArtifactRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...

    def create(
        self, project_id: str, logical_name: str, content_sha256: str,
        manifest_sha256: str, manifest_json: str,
    ) -> ArtifactRevision: ...

    def get(self, artifact_id: str, revision: int) -> ArtifactRevision: ...

    def mark_finalized(self, artifact_id: str, revision: int) -> None: ...


class ArtifactService:
    def __init__(self, repository: ArtifactRepository, cas: ArtifactCAS) -> None:
        self.repository = repository
        self.cas = cas

    def create_revision(
        self,
        content: bytes | str | os.PathLike[str],
        manifest: ArtifactManifest,
        *,
        project_id: str,
        logical_name: str,
    ) -> ArtifactRevision:
        """Append a draft to the artifact identified by project and logical name."""
        manifest_bytes = manifest.canonical_json()
        content_sha256 = self.cas.put(content).name
        if content_sha256 != manifest.content_sha256:
            raise IntegrityError("Manifest content SHA-256 does not match the supplied content")
        with self.repository.transaction():
            return self.repository.create(
                project_id, logical_name, content_sha256,
                hashlib.sha256(manifest_bytes).hexdigest(), manifest_bytes.decode("utf-8"),
            )

    def finalize(self, artifact_id: str, revision: int) -> ArtifactRevision:
        with self.repository.transaction():
            record = self.repository.get(artifact_id, revision)
            if record.status == "FINALIZED":
                raise FinalizedRevisionError(f"Artifact {artifact_id} revision {revision} is finalized")
            self._verify(record)
            self.repository.mark_finalized(artifact_id, revision)
        return replace(record, status="FINALIZED")

    def verify_revision(self, artifact_id: str, revision: int) -> None:
        self._verify(self.repository.get(artifact_id, revision))

    def _verify(self, record: ArtifactRevision) -> None:
        if not isinstance(record.manifest_json, str):
            raise IntegrityError("Stored manifest JSON must be text")
        manifest_bytes = record.manifest_json.encode("utf-8")
        if hashlib.sha256(manifest_bytes).hexdigest() != record.manifest_sha256:
            raise IntegrityError("Manifest SHA-256 does not match the stored hash")
        try:
            manifest = json.loads(manifest_bytes)
        except ValueError as exc:
            raise IntegrityError("Invalid artifact manifest JSON") from exc
        if not isinstance(manifest, dict) or manifest.get("content_sha256") != record.content_sha256:
            raise IntegrityError("Manifest content SHA-256 does not match the stored hash")
        inputs = manifest.get("input_artifact_hashes")
        if not isinstance(inputs, list) or any(not isinstance(item, str) for item in inputs):
            raise IntegrityError("Manifest input_artifact_hashes must be a list of hashes")

        for content_sha256 in (record.content_sha256, *inputs):
            try:
                self.cas.verify(content_sha256)
            except IntegrityError:
                raise
            except (OSError, ValueError) as exc:
                raise IntegrityError(f"Cannot verify CAS object {content_sha256}") from exc

    def diff(self, artifact_id: str, from_revision: int, to_revision: int) -> str:
        """Return a unified diff of two verified UTF-8 revisions of one artifact."""
        before = self.repository.get(artifact_id, from_revision)
        after = self.repository.get(artifact_id, to_revision)
        self._verify(before)
        self._verify(after)
        lines = unified_diff(
            StringIO(self.cas.get(before.content_sha256).decode("utf-8")).readlines(),
            StringIO(self.cas.get(after.content_sha256).decode("utf-8")).readlines(),
            fromfile=f"{artifact_id}@{from_revision}",
            tofile=f"{artifact_id}@{to_revision}",
        )
        return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines)
