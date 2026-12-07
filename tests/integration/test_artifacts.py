import hashlib
import sqlite3
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from aeroforge.application.artifacts import ArtifactService, FinalizedRevisionError
from aeroforge.domain.artifact import ArtifactManifest, IntegrityError
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.cas = FileSystemCAS(self.root)
        self.connection = connect(self.root / "db.sqlite")
        self.addCleanup(self.connection.close)
        migrate(self.connection)
        self.connection.execute("INSERT INTO projects (id) VALUES ('project')")
        self.service = ArtifactService(SqliteArtifactRepository(self.connection), self.cas)

    def create_revision(self, content, inputs=()):
        manifest = ArtifactManifest(
            schema_version=1,
            content_sha256=hashlib.sha256(content).hexdigest(),
            producer_task="task",
            input_artifact_hashes=inputs,
            tool_versions={"z": "1", "a": "2"},
            model_revision=None,
            created_at="2026-12-07T00:00:00Z",
        )
        revision = self.service.create_revision(
            content, manifest, project_id="project", logical_name="report",
        )
        self.assertEqual(revision.manifest_sha256, manifest.manifest_sha256)
        return revision

    def test_manifest_canonical_utf8(self):
        manifest = ArtifactManifest(1, "a" * 64, "tâche", (), {"z": "1", "a": "2"}, None, "now")
        expected = (
            '{"content_sha256":"' + "a" * 64 + '","created_at":"now","input_artifact_hashes":[],'
            '"model_revision":null,"producer_task":"tâche","schema_version":1,"tool_versions":{"a":"2","z":"1"}}'
        ).encode()
        self.assertEqual(manifest.canonical_json(), expected)
        self.assertEqual(manifest.manifest_sha256, hashlib.sha256(expected).hexdigest())

    def test_same_content_from_bytes_and_path_uses_same_readonly_object(self):
        data = b"report\n" * (256 * 1024)
        source = self.root / "source"
        source.write_bytes(data)
        path = self.cas.put(source)
        content_hash = hashlib.sha256(data).hexdigest()
        self.assertEqual(path, self.root / "cas" / "sha256" / content_hash[:2] / content_hash[2:4] / content_hash)
        inode = path.stat().st_ino
        self.assertEqual(self.cas.put(data), path)
        self.assertEqual(path.stat().st_ino, inode)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o444)
        self.assertEqual(self.cas.get(content_hash), data)

    def test_tampered_cas_file_fails_read_and_revision_verification(self):
        revision = self.create_revision(b"original")
        path = self.cas.path_for(revision.content_sha256)
        path.chmod(0o644)
        path.write_bytes(b"tampered")
        with self.assertRaises(IntegrityError):
            self.cas.get(revision.content_sha256)
        with self.assertRaises(IntegrityError):
            self.service.verify_revision(revision.artifact_id, revision.revision)

    def test_tampered_manifest_json_fails_verification(self):
        revision = self.create_revision(b"original")
        self.connection.execute(
            "UPDATE artifact_revisions SET manifest_json = ? WHERE artifact_id = ? AND revision = ?",
            (revision.manifest_json + " ", revision.artifact_id, revision.revision),
        )
        with self.assertRaisesRegex(IntegrityError, "Manifest SHA-256"):
            self.service.verify_revision(revision.artifact_id, revision.revision)

    def test_finalized_revision_cannot_be_changed_or_replaced(self):
        first = self.create_revision(b"old\n")
        self.assertEqual(UUID(first.artifact_id).version, 4)
        finalized = self.service.finalize(first.artifact_id, first.revision)
        self.assertEqual(finalized.status, "FINALIZED")
        with self.assertRaises(FinalizedRevisionError):
            self.service.finalize(first.artifact_id, first.revision)
        for statement in (
            "UPDATE artifact_revisions SET status = 'DRAFT'",
            "UPDATE artifact_revisions SET manifest_json = manifest_json",
            "DELETE FROM artifact_revisions",
            "INSERT OR REPLACE INTO artifact_revisions SELECT * FROM artifact_revisions",
        ):
            with self.subTest(statement=statement), self.assertRaises(sqlite3.IntegrityError):
                self.connection.execute(statement)
        next_revision = self.create_revision(b"new")
        self.assertEqual(next_revision.artifact_id, first.artifact_id)
        self.assertEqual(next_revision.revision, first.revision + 1)
        self.assertEqual(next_revision.status, "DRAFT")
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                "UPDATE OR REPLACE artifact_revisions SET revision = ? WHERE revision = ?",
                (first.revision, next_revision.revision),
            )
        self.assertEqual(SqliteArtifactRepository(self.connection).get(first.artifact_id, first.revision), finalized)
        diff = self.service.diff(first.artifact_id, first.revision, next_revision.revision)
        self.assertIn("@@ -1 +1 @@\n-old\n+new\n\\ No newline at end of file\n", diff)

    def test_missing_input_fails_verification_and_keeps_revision_draft(self):
        data = b"input"
        input_hash = hashlib.sha256(data).hexdigest()
        revision = self.create_revision(b"output", (input_hash,))
        with self.assertRaisesRegex(IntegrityError, input_hash):
            self.service.verify_revision(revision.artifact_id, revision.revision)
        with self.assertRaises(IntegrityError):
            self.service.finalize(revision.artifact_id, revision.revision)
        self.assertEqual(SqliteArtifactRepository(self.connection).get(revision.artifact_id, revision.revision), revision)
        self.cas.put(data)
        self.service.verify_revision(revision.artifact_id, revision.revision)
        self.service.finalize(revision.artifact_id, revision.revision)

    def test_hash_validation_rejects_path_traversal(self):
        for invalid_hash in ("../../outside", "A" * 64, "f" * 63, "f" * 64 + "\n"):
            with self.subTest(invalid_hash=invalid_hash), self.assertRaises(ValueError):
                self.cas.get(invalid_hash)

    def test_cas_refuses_symlinked_storage_directories(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.root / "cas").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            self.cas.put(b"report")
        self.assertEqual(list(outside.iterdir()), [])

    def test_crash_before_rename_publishes_no_object(self):
        data = b"interrupted"
        path = self.cas.path_for(hashlib.sha256(data).hexdigest())
        child = subprocess.run(
            [
                sys.executable, "-c",
                "import os, sys\n"
                "from aeroforge.infrastructure.artifacts import cas\n"
                "cas.os.replace = lambda *args, **kwargs: os._exit(73)\n"
                "cas.FileSystemCAS(sys.argv[1]).put(b'interrupted')\n",
                str(self.root),
            ],
            check=False,
            timeout=10,
        )
        self.assertEqual(child.returncode, 73)
        self.assertFalse(path.exists())
        self.assertEqual(len(list(path.parent.glob(".*.tmp"))), 1)
        with self.assertRaises(FileNotFoundError):
            self.cas.get(path.name)
        self.assertEqual(self.cas.put(data), path)
        self.assertEqual(self.cas.get(path.name), data)

    def test_migration_down_removes_artifact_tables_with_finalized_data(self):
        revision = self.create_revision(b"report")
        self.service.finalize(revision.artifact_id, revision.revision)
        migrate(self.connection, target_version=2)
        self.assertEqual(self.connection.execute("SELECT id FROM projects").fetchall(), [("project",)])
        self.assertEqual(
            self.connection.execute("SELECT name FROM sqlite_schema WHERE name GLOB 'artifact*'").fetchall(), [],
        )
        migrate(self.connection)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM artifact_revisions").fetchone(), (0,))
