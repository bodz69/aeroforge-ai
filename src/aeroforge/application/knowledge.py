"""Ingest UTF-8 sources, retrieve text, and verify citations."""

import hashlib
import json
import re
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from aeroforge.application.artifacts import ArtifactCAS
from aeroforge.domain.artifact import IntegrityError
from aeroforge.domain.knowledge import (
    Chunk,
    Citation,
    CitationError,
    RetrievedText,
    SearchHit,
    SourceVersion,
    TrustTier,
)

_PARAGRAPH = re.compile(r"\S.*?(?=(?>\r\n|[\r\n])[^\S\r\n]*[\r\n]|\Z)", re.DOTALL)
_MAX_CHARS = 800


class KnowledgeRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...

    def get_or_create_source(self, uri: str, trust_tier: TrustTier) -> str: ...

    def version_for_hash(self, source_id: str, content_sha256: str) -> SourceVersion | None: ...

    def add_version(self, version: SourceVersion, chunks: Iterator[Chunk]) -> None: ...

    def search(
        self, match: str, k: int, version_ids: Sequence[str] | None,
    ) -> list[SearchHit]: ...

    def citation_for_chunk(self, chunk_id: str) -> Citation | None: ...


def _paragraph_spans(text: str) -> Iterator[tuple[int, int]]:
    for paragraph in _PARAGRAPH.finditer(text):
        start = paragraph.start()
        end = start + len(paragraph[0].rstrip())
        while end - start > _MAX_CHARS:
            limit = start + _MAX_CHARS
            # Prefer a word boundary in the latter half of an oversized chunk.
            split = next(
                (pos for pos in range(limit, start + _MAX_CHARS // 2, -1)
                 if text[pos - 1].isspace()),
                limit,
            )
            yield start, split
            start = split
        yield start, end


def _chunk_text(version_id: str, text: str) -> Iterator[Chunk]:
    for ordinal, (start, end) in enumerate(_paragraph_spans(text)):
        yield Chunk(f"{version_id}:{ordinal}", version_id, ordinal, start, end, text[start:end])


class KnowledgeService:
    def __init__(self, repository: KnowledgeRepository, cas: ArtifactCAS) -> None:
        self.repository = repository
        self.cas = cas

    def ingest(
        self, uri: str, content: bytes, trust_tier: TrustTier, provenance: object,
    ) -> SourceVersion:
        """Keep one immutable version per URI and distinct content hash."""
        text = content.decode("utf-8")
        provenance_json = json.dumps(provenance, ensure_ascii=False, sort_keys=True, allow_nan=False)
        content_sha256 = self.cas.put(content).name
        with self.repository.transaction():
            source_id = self.repository.get_or_create_source(uri, trust_tier)
            existing = self.repository.version_for_hash(source_id, content_sha256)
            if existing is not None:
                return existing
            version = SourceVersion(
                str(uuid4()), source_id, content_sha256, provenance_json, datetime.now(UTC).isoformat(),
            )
            self.repository.add_version(version, _chunk_text(version.source_version_id, text))
            return version

    def search(
        self, query: str, k: int = 10, *, version_ids: Sequence[str] | None = None,
    ) -> list[SearchHit]:
        """Search the latest versions by default, or only the explicitly pinned versions."""
        terms = dict.fromkeys(query.replace("\x00", " ").split())
        if k <= 0 or not terms or (version_ids is not None and not version_ids):
            return []
        match = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
        return self.repository.search(match, k, version_ids)

    def resolve_citation(self, citation: Citation) -> RetrievedText:
        recorded = self.repository.citation_for_chunk(citation.chunk_id)
        if (
            recorded is None
            or citation.source_version_id != recorded.source_version_id
            or citation.content_sha256 != recorded.content_sha256
            or not recorded.start_char <= citation.start_char < citation.end_char <= recorded.end_char
        ):
            raise CitationError("Citation does not match a stored source version and chunk")

        try:
            content = self.cas.get(citation.content_sha256)
            if hashlib.sha256(content).hexdigest() != citation.content_sha256:
                raise IntegrityError("Source content SHA-256 does not match")
            text = content.decode("utf-8")
        except (OSError, ValueError) as exc:
            raise CitationError("Cannot verify cited source bytes") from exc

        quote = text[citation.start_char:citation.end_char]
        if citation.end_char > len(text) or quote != citation.quote:
            raise CitationError("Citation quote does not match the source character range")
        return RetrievedText(quote)
