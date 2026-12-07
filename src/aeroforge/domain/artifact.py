"""Artifact manifests and integrity errors."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


class IntegrityError(ValueError):
    """Artifact bytes or their recorded provenance failed verification."""


@dataclass(frozen=True)
class ArtifactManifest:
    schema_version: int
    content_sha256: str
    producer_task: str
    input_artifact_hashes: Sequence[str]
    tool_versions: Mapping[str, str]
    model_revision: str | None
    created_at: str

    def canonical_json(self) -> bytes:
        return json.dumps(
            {
                "schema_version": self.schema_version,
                "content_sha256": self.content_sha256,
                "producer_task": self.producer_task,
                "input_artifact_hashes": list(self.input_artifact_hashes),
                "tool_versions": dict(self.tool_versions),
                "model_revision": self.model_revision,
                "created_at": self.created_at,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

    @property
    def manifest_sha256(self) -> str:
        return hashlib.sha256(self.canonical_json()).hexdigest()
