"""SQLite storage and FTS5 retrieval for versioned knowledge."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager
from uuid import uuid4

from aeroforge.domain.knowledge import (
    Chunk,
    Citation,
    RetrievedText,
    SearchHit,
    Source,
    SourceVersion,
    TrustTier,
)
from aeroforge.infrastructure.db import write_transaction


class SqliteKnowledgeRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def transaction(self) -> AbstractContextManager[None]:
        return write_transaction(self.connection)

    def get_or_create_source(self, uri: str, trust_tier: TrustTier) -> str:
        row = self.connection.execute("SELECT source_id FROM sources WHERE uri = ?", (uri,)).fetchone()
        if row is not None:
            (source_id,) = row
            return str(source_id)
        source_id = str(uuid4())
        self.connection.execute(
            "INSERT INTO sources (source_id, uri, trust_tier) VALUES (?, ?, ?)",
            (source_id, uri, trust_tier),
        )
        return source_id

    def version_for_hash(self, source_id: str, content_sha256: str) -> SourceVersion | None:
        row = self.connection.execute(
            """
            SELECT source_version_id, source_id, content_sha256, provenance_json, fetched_at
            FROM source_versions WHERE source_id = ? AND content_sha256 = ?
            """,
            (source_id, content_sha256),
        ).fetchone()
        return SourceVersion(*row) if row is not None else None

    def add_version(self, version: SourceVersion, chunks: Iterator[Chunk]) -> None:
        self.connection.execute(
            """
            INSERT INTO source_versions
                (source_version_id, source_id, content_sha256, provenance_json, fetched_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (version.source_version_id, version.source_id, version.content_sha256,
             version.provenance_json, version.fetched_at),
        )
        self.connection.executemany(
            """
            INSERT INTO chunks (chunk_id, source_version_id, ordinal, start_char, end_char, text)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                (chunk.chunk_id, chunk.source_version_id, chunk.ordinal, chunk.start_char,
                 chunk.end_char, chunk.text)
                for chunk in chunks
            ),
        )

    def search(
        self, match: str, k: int, version_ids: Sequence[str] | None,
    ) -> list[SearchHit]:
        if version_ids is None:
            version_filter = """
                v.version_order = (
                    SELECT MAX(version_order) FROM source_versions WHERE source_id = s.source_id
                )
            """
        else:
            placeholders = ", ".join("?" for _ in version_ids)
            version_filter = f"v.source_version_id IN ({placeholders})"

        rows = self.connection.execute(
            f"""
            SELECT s.source_id, s.uri, s.trust_tier, c.ordinal,
                c.source_version_id, c.chunk_id, v.content_sha256,
                c.start_char, c.end_char, c.text, bm25(chunks_fts)
            FROM chunks_fts
            JOIN chunks AS c ON c.rowid = chunks_fts.rowid
            JOIN source_versions AS v ON v.source_version_id = c.source_version_id
            JOIN sources AS s ON s.source_id = v.source_id
            WHERE chunks_fts MATCH ? AND {version_filter}
            ORDER BY bm25(chunks_fts), s.uri, c.ordinal, v.version_order DESC
            LIMIT ?
            """,
            (match, *(version_ids or ()), k),
        )
        hits = []
        for source_id, uri, tier, ordinal, version_id, chunk_id, digest, start, end, quote, score in rows:
            source = Source(source_id, uri, TrustTier(tier))
            citation = Citation(version_id, chunk_id, digest, start, end, quote)
            hits.append(SearchHit(source, ordinal, RetrievedText(quote), citation, score))
        return hits

    def citation_for_chunk(self, chunk_id: str) -> Citation | None:
        row = self.connection.execute(
            """
            SELECT c.source_version_id, c.chunk_id, v.content_sha256, c.start_char, c.end_char, c.text
            FROM chunks AS c JOIN source_versions AS v USING (source_version_id)
            JOIN sources AS s USING (source_id)
            WHERE c.chunk_id = ?
            """,
            (chunk_id,),
        ).fetchone()
        return Citation(*row) if row is not None else None
