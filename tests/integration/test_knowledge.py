import json
import sqlite3
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.application.knowledge import KnowledgeService
from aeroforge.domain.knowledge import CitationError, RetrievedText, TrustTier
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.knowledge import SqliteKnowledgeRepository


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.db = connect(root / "knowledge.db")
        self.addCleanup(self.db.close)
        if ("ENABLE_FTS5",) not in self.db.execute("PRAGMA compile_options").fetchall():
            self.skipTest("SQLite was built without ENABLE_FTS5")
        migrate(self.db)
        self.cas = FileSystemCAS(root)
        self.service = KnowledgeService(SqliteKnowledgeRepository(self.db), self.cas)

    def ingest(self, text):
        return self.service.ingest("fixture:note", text.encode(), TrustTier.OFFICIAL, {"note": "mô phỏng"})

    def test_reingest_deduplicates_and_preserves_original_provenance(self):
        version = self.ingest("PX4 simulation")
        self.assertEqual(
            self.service.ingest("fixture:note", b"PX4 simulation", TrustTier.GENERAL_WEB, {"new": True}),
            version,
        )
        self.assertEqual(json.loads(version.provenance_json), {"note": "mô phỏng"})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_versions").fetchone(), (1,))
        (hit,) = self.service.search("simulation")
        self.assertEqual(hit.source.trust_tier, TrustTier.OFFICIAL)

    def test_new_version_is_latest_and_old_citations_still_resolve(self):
        first = self.ingest("Alpha version")
        (old_hit,) = self.service.search("alpha")
        second = self.ingest("Beta version")
        self.assertNotEqual(first.source_version_id, second.source_version_id)
        self.assertEqual(first.source_id, second.source_id)
        self.assertEqual(self.service.search("alpha"), [])
        self.assertEqual(self.service.search("version")[0].citation.source_version_id, second.source_version_id)
        self.assertEqual(self.service.search("version", version_ids=[first.source_version_id]), [old_hit])
        self.assertEqual(self.service.search("version", version_ids=[]), [])
        self.assertEqual(self.service.resolve_citation(old_hit.citation), RetrievedText("Alpha version"))
        self.assertEqual(self.ingest("Alpha version"), first)
        self.assertEqual(self.service.search("alpha"), [])
        with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
            self.db.execute("UPDATE source_versions SET provenance_json = '{}'")

    def test_tampered_bytes_raise_citation_error(self):
        version = self.ingest("A source note")
        (hit,) = self.service.search("note")
        path = self.cas.path_for(version.content_sha256)
        path.chmod(0o644)
        path.write_bytes(b"A different note")
        with self.assertRaises(CitationError):
            self.service.resolve_citation(hit.citation)

    def test_nonexistent_version_or_chunk_and_invalid_quote_raise_citation_error(self):
        self.ingest("A source note")
        (hit,) = self.service.search("note")
        for citation in (
            replace(hit.citation, source_version_id="missing-version"),
            replace(hit.citation, chunk_id="missing-chunk"),
            replace(hit.citation, quote="incorrect quote"),
            replace(hit.citation, content_sha256="0" * 64),
            replace(hit.citation, end_char=hit.citation.end_char + 1),
        ):
            with self.subTest(citation=citation), self.assertRaises(CitationError):
                self.service.resolve_citation(citation)

        self.db.execute("DELETE FROM sources")
        with self.assertRaises(CitationError):
            self.service.resolve_citation(hit.citation)

    def test_exact_offsets_include_unicode_line_endings_and_oversized_paragraphs(self):
        long_paragraph = "đ" * 835 + " " + "UAV mô phỏng " * 85
        text = "  Điện áp\r\ntrong mô phỏng.  \r\n \t\r\n" + long_paragraph + "\r\n\r\nEnd 🚁.\r\n"
        self.ingest(text)
        rows = self.db.execute(
            "SELECT ordinal, start_char, end_char, text FROM chunks ORDER BY ordinal",
        ).fetchall()
        self.assertEqual(rows[0], (0, 2, text.index(".") + 1, "Điện áp\r\ntrong mô phỏng."))
        self.assertEqual(rows[-1][3], "End 🚁.")
        self.assertEqual("".join(row[3] for row in rows[1:-1]), long_paragraph.rstrip())
        for index, (ordinal, start, end, chunk) in enumerate(rows):
            self.assertEqual(ordinal, index)
            self.assertLessEqual(end - start, 800)
            self.assertEqual(text[start:end], chunk)
        hits = self.service.search("điện")
        self.assertEqual(len(hits), 1)
        self.assertEqual(self.service.resolve_citation(hits[0].citation), hits[0].text)

    def test_fts_tracks_direct_changes_and_cascading_deletes(self):
        self.ingest("alpha\n\nbeta")
        self.db.execute("UPDATE chunks SET text = 'gamma' WHERE ordinal = 0")
        self.assertEqual(self.service.search("alpha"), [])
        self.assertEqual(len(self.service.search("gamma")), 1)
        self.db.execute("DELETE FROM chunks WHERE ordinal = 0")
        self.assertEqual(self.service.search("gamma"), [])
        self.assertEqual(len(self.service.search("beta")), 1)
        self.db.execute("DELETE FROM sources")
        self.assertEqual(self.service.search("beta"), [])
        # The MATCH query through the virtual table checks the index without the content join.
        for term in ("alpha", "beta", "gamma"):
            self.assertEqual(
                self.db.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?", (term,)).fetchall(),
                [],
            )
        self.db.execute("INSERT INTO chunks_fts (chunks_fts, rank) VALUES ('integrity-check', 1)")

    def test_migration_down_and_back_up(self):
        self.ingest("alpha")
        migrate(self.db, target_version=3)
        self.assertEqual(
            self.db.execute(
                "SELECT name FROM sqlite_schema WHERE name GLOB 'source*' OR name GLOB 'chunk*'",
            ).fetchall(),
            [],
        )
        migrate(self.db)
        self.assertEqual(self.service.search("alpha"), [])
        self.ingest("beta")
        self.assertEqual(len(self.service.search("beta")), 1)

    def test_eval_runner(self):
        root = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            [sys.executable, str(root / "evals/runners/citation_eval.py")],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("recall@10 =", result.stdout)
        self.assertIn("citation_correctness = 1.000", result.stdout)
