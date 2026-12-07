import json
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from aeroforge.application import slice as steps
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.slice import SqliteSlice
from aeroforge.slice import SliceSummary, run_slice

QUESTION = "How does SQLite FTS5 search work?"


class VerticalSliceTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data_dir = Path(temporary.name)

    def query(self, sql: str) -> list[tuple]:
        with closing(connect(self.data_dir / "slice.sqlite3")) as connection:
            return connection.execute(sql).fetchall()

    def assert_rejected(self, summary: SliceSummary, finding: str) -> None:
        self.assertEqual(summary["verdict"], "FAIL")
        self.assertIsNone(summary["lesson_id"])
        self.assertEqual(self.query("SELECT COUNT(*) FROM lesson_candidates"), [(0,)])
        [(verdict, findings_json)] = self.query("SELECT verdict, findings_json FROM reviews")
        self.assertEqual(verdict, "REJECT")
        self.assertIn(finding, json.loads(findings_json))

    def test_happy_path(self) -> None:
        summary = run_slice(self.data_dir, QUESTION)
        self.assertEqual(summary["verdict"], "PASS")
        self.assertEqual(len(summary["task_ids"]), 8)
        self.assertEqual(self.query("SELECT DISTINCT state FROM tasks"), [("COMPLETED",)])
        self.assertEqual(
            self.query("SELECT task_id, reviewer, verdict FROM reviews"),
            [(summary["task_ids"][3], "slice-reviewer", "APPROVE")],
        )
        [(lesson_id, status, required, refs_json)] = self.query(
            "SELECT lesson_id, status, review_required, source_refs_json FROM lesson_candidates",
        )
        self.assertEqual((lesson_id, status, required), (summary["lesson_id"], "CANDIDATE", 1))
        refs = json.loads(refs_json)
        self.assertIn(
            (refs[0]["version_id"], refs[0]["sha256"]),
            self.query("SELECT source_version_id, content_sha256 FROM source_versions"),
        )
        self.assertEqual(refs[-1]["sha256"], summary["artifact_hashes"]["evidence"])
        self.assertEqual(
            self.query("""SELECT r.frozen FROM tasks t
                          JOIN requirement_versions r ON t.requirement_version_id = r.id
                          WHERE t.id LIKE '%:proposal'"""),
            [(1,)],
        )

    def test_fresh_runs_have_identical_artifact_hashes(self) -> None:
        first = run_slice(self.data_dir / "first", QUESTION)
        second = run_slice(self.data_dir / "second", QUESTION)
        self.assertEqual((first["verdict"], second["verdict"]), ("PASS", "PASS"))
        self.assertEqual(first["artifact_hashes"], second["artifact_hashes"])
        manifests = []
        for directory in ("first", "second"):
            with closing(connect(self.data_dir / directory / "slice.sqlite3")) as connection:
                manifests.append(connection.execute(
                    """SELECT logical_name, status, manifest_sha256 FROM artifacts
                       JOIN artifact_revisions USING (artifact_id) ORDER BY logical_name""",
                ).fetchall())
        self.assertEqual(manifests[0], manifests[1])
        self.assertEqual([(name, status) for name, status, _ in manifests[0]],
                         [("evidence", "FINALIZED"), ("proposal", "FINALIZED")])

    def test_tampering_before_verification_fails(self) -> None:
        verify = steps.verify_evidence

        def tamper_then_verify(store: SqliteSlice) -> steps.Verification:
            proposal = store.artifact("proposal")
            blob = FileSystemCAS(self.data_dir).path_for(proposal.content_sha256)
            blob.chmod(0o600)
            blob.write_bytes(b"tampered")
            return verify(store)

        with patch.object(steps, "verify_evidence", tamper_then_verify):
            summary = run_slice(self.data_dir, QUESTION)
        self.assert_rejected(summary, "proposal_integrity")
        self.assertIn("evidence_integrity", json.loads(self.query("SELECT findings_json FROM reviews")[0][0]))

    def test_unresolved_citation_fails(self) -> None:
        render = steps.render_proposal

        def render_invalid(answer: list[steps.Quote], requirement: steps.Requirement) -> bytes:
            quote = answer[0].copy()
            quote["ordinal"] += 1000
            return render([quote], requirement)

        with patch.object(steps, "render_proposal", render_invalid):
            summary = run_slice(self.data_dir, QUESTION)
        self.assert_rejected(summary, "citations_resolve")

    def test_missing_acceptance_criterion_fails(self) -> None:
        render = steps.render_proposal

        def render_incomplete(answer: list[steps.Quote], requirement: steps.Requirement) -> bytes:
            return render(answer, requirement).replace(b"## Cited answer", b"## Excerpt")

        with patch.object(steps, "render_proposal", render_incomplete):
            summary = run_slice(self.data_dir, QUESTION)
        self.assert_rejected(summary, "acceptance_criteria")

    def test_same_producer_and_reviewer_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "different identity"):
            run_slice(self.data_dir, QUESTION, producer="same", reviewer="same")
        self.assertFalse((self.data_dir / "slice.sqlite3").exists())

    def test_sigkill_resumes_without_duplicate_artifacts(self) -> None:
        ready = self.data_dir / "ready"
        pause_before_finalize = """
import sys
from pathlib import Path
from threading import Event
from aeroforge.application.artifacts import ArtifactService
from aeroforge.slice import run_slice

ready, data_dir, question = sys.argv[1:]

def pause(*args, **kwargs):
    Path(ready).touch()
    Event().wait()

ArtifactService.finalize = pause
run_slice(data_dir, question)
"""
        with subprocess.Popen(
            [sys.executable, "-c", pause_before_finalize, str(ready), str(self.data_dir), QUESTION],
        ) as producer:
            try:
                deadline = time.monotonic() + 15
                while not ready.exists() and producer.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(ready.exists(), "producer did not persist the proposal draft")
                self.assertEqual(self.query("SELECT status FROM artifact_revisions"), [("DRAFT",)])
            finally:
                producer.kill()
                producer.wait(timeout=5)
        self.assertEqual(producer.returncode, -9)

        resumed = subprocess.run(
            [sys.executable, "-m", "aeroforge.slice", "run", "--data-dir", str(self.data_dir),
             "--question", QUESTION],
            capture_output=True, text=True, timeout=20, check=True,
        )
        summary = json.loads(resumed.stdout)
        self.assertEqual(summary["verdict"], "PASS")
        self.assertEqual(self.query("SELECT attempt FROM tasks WHERE id LIKE '%:proposal'"), [(2,)])
        self.assertEqual(
            self.query("""SELECT logical_name, revision, status FROM artifacts
                          JOIN artifact_revisions USING (artifact_id) ORDER BY logical_name"""),
            [("evidence", 1, "FINALIZED"), ("proposal", 1, "FINALIZED")],
        )
        self.assertEqual(self.query("SELECT COUNT(*) FROM reviews"), [(1,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM lesson_candidates"), [(1,)])
