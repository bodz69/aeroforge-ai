"""Exercise worker recovery and snapshots through their operational entry points."""

import errno
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from threading import Event, Thread
from time import monotonic, sleep, time

import pytest

from aeroforge.application.artifacts import ArtifactService
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS, IntegrityError
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.ops import backup as backup_module
from aeroforge.ops.backup import DATABASE_NAME, backup, restore, verify_backup
from aeroforge.ops.health import health, watchdog
from aeroforge.ops.lifecycle import startup
from aeroforge.workers.runner import run_worker


@pytest.fixture
def data(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    with closing(connect(root / DATABASE_NAME)) as db:
        migrate(db)
        db.execute("INSERT INTO projects VALUES ('p')")
        db.execute("INSERT INTO requirement_versions VALUES ('r', 'p', 1, 'external-fingerprint')")
        db.execute(
            """
            INSERT INTO tasks (id, project_id, requirement_version_id, state, idempotency_key, available_at)
            VALUES ('t', 'p', 'r', 'READY', 'idempotency', ?)
            """,
            (time() - 10,),
        )
    return root


@contextmanager
def worker(data):
    script = """
import sys
from pathlib import Path
from aeroforge.workers.runner import run_worker

def handler(context):
    Path(sys.argv[2]).touch()
    if context.stop_requested.wait(30):
        Path(sys.argv[3]).touch()

run_worker(sys.argv[1], 'process-worker', handler, lease_s=1, poll_s=0.01)
"""
    started, cancelled = data / "started", data / "cancelled"
    with subprocess.Popen(
        [sys.executable, "-c", script, str(data / DATABASE_NAME), str(started), str(cancelled)],
        stderr=subprocess.PIPE,
    ) as process:
        try:
            deadline = monotonic() + 5
            while not started.exists():
                assert process.poll() is None, process.communicate()[1].decode()
                assert monotonic() < deadline, "worker failed to claim task"
                sleep(0.01)
            yield process
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


def test_killed_worker_recovers_expired_lease(data):
    with worker(data) as process:
        process.kill()
        assert process.wait(timeout=5) == -signal.SIGKILL
    with closing(connect(data / DATABASE_NAME)) as db:
        assert db.execute("SELECT state FROM tasks").fetchone() == ("RUNNING",)
        queue = SqliteWorkerQueue(db, clock=lambda: time() + 2)
        startup(queue, data)
        assert db.execute("SELECT state, lease_owner FROM tasks").fetchone() == ("READY", None)
        lease = queue.claim_next("replacement", 10)
        assert lease is not None and lease.token == 2


def test_sigterm_interrupts_and_cancels(data):
    with worker(data) as process:
        process.terminate()
        assert process.wait(timeout=5) == 0
    assert (data / "cancelled").is_file()
    with closing(connect(data / DATABASE_NAME)) as db:
        assert db.execute("SELECT state, lease_owner FROM tasks").fetchone() == ("INTERRUPTED", None)
        assert db.execute("SELECT finished_at FROM task_attempts").fetchone()[0]


def test_startup_checks_schema_and_quarantines_ownerless_running(data):
    with closing(connect(data / DATABASE_NAME)) as db:
        migrate(db, 9)
        queue = SqliteWorkerQueue(db)
        with pytest.raises(ValueError, match="schema version 9"):
            startup(queue, data)
        migrate(db)
        db.execute("UPDATE tasks SET state = 'RUNNING', lease_until = '2000-01-01'")
        startup(queue, data)
        queue.reap_expired()
        assert db.execute("SELECT state, quarantined FROM tasks").fetchone() == ("INTERRUPTED", 1)
        assert db.execute("SELECT actor FROM audit_events").fetchone() == ("startup-quarantine",)


def _sample_artifacts(data):
    cas = FileSystemCAS(data)
    content = cas.put(b"output").name
    input_hash = cas.put(b"input").name
    unreferenced = cas.put(b"orphan").name
    requirement_blob = cas.put(b"requirement").name
    manifest = json.dumps({"content_sha256": content, "input_artifact_hashes": [input_hash]})
    with closing(connect(data / DATABASE_NAME)) as db:
        db.execute("UPDATE requirement_versions SET sha256 = ?", (requirement_blob,))
        artifacts = SqliteArtifactRepository(db)
        revision = artifacts.create(
            "p", "evidence", content, hashlib.sha256(manifest.encode()).hexdigest(), manifest,
        )
        ArtifactService(artifacts, cas).finalize(revision.artifact_id, revision.revision)
    return revision, {content, input_hash, requirement_blob}, unreferenced


def test_online_backup_wipe_restore_and_verify(data, tmp_path, monkeypatch):
    revision, hashes, orphan = _sample_artifacts(data)
    db_path = data / DATABASE_NAME
    with closing(connect(db_path)) as live:
        live.execute("BEGIN IMMEDIATE")
        live.execute("UPDATE tasks SET state = 'RUNNING'")
        record_event = backup_module.record_event

        def release_writer(connection, event, when):
            # Keep the writer active through the snapshot and release it for the history write.
            assert live.in_transaction
            live.rollback()
            record_event(connection, event, when)

        with monkeypatch.context() as patch:
            patch.setattr(backup_module, "record_event", release_writer)
            snapshot = backup(data, tmp_path / "backups", keep=1)
    manifest = verify_backup(snapshot, database=db_path)
    assert set(manifest["objects"]) == hashes
    assert not FileSystemCAS(snapshot).path_for(orphan).exists()
    before = health(data)
    assert before["db"] == {"ok": True, "journal_mode": "wal"}
    assert before["last_backup_age_s"] >= 0
    assert before["last_successful_restore_test_at"]
    assert before["queue"]["depth"] == 1
    assert before["queue"]["oldest_ready_age_s"] >= 10

    with pytest.raises(ValueError, match="empty"):
        restore(snapshot, data)
    shutil.rmtree(data)
    data.mkdir()
    assert restore(snapshot, data) == manifest
    with closing(connect(db_path)) as db:
        assert db.execute("SELECT id, state, idempotency_key FROM tasks").fetchall() == [
            ("t", "READY", "idempotency"),
        ]
        ArtifactService(SqliteArtifactRepository(db), FileSystemCAS(data)).verify_revision(
            revision.artifact_id, revision.revision,
        )
    assert watchdog(data)["reaped"] == 0


def test_tampered_backup_refused_without_publishing(data, tmp_path):
    revision, _, _ = _sample_artifacts(data)
    snapshot = backup(data, tmp_path / "backups")
    target = tmp_path / "empty"
    target.mkdir()
    artifact = FileSystemCAS(snapshot).path_for(revision.content_sha256)
    artifact.chmod(0o600)
    artifact.write_bytes(b"tampered")
    with pytest.raises(IntegrityError, match="SHA-256"):
        restore(snapshot, target)
    assert list(target.iterdir()) == []


def test_cas_disk_full_does_not_publish_partial_object(data, monkeypatch):
    cas = FileSystemCAS(data)
    payload = b"partial write"
    original_write = os.write
    first = True

    def disk_full(fd, content):
        nonlocal first
        if first:
            first = False
            return original_write(fd, content[:3])
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(os, "write", disk_full)
    path = cas.path_for(hashlib.sha256(payload).hexdigest())
    with pytest.raises(OSError) as failure:
        cas.put(payload)
    assert failure.value.errno == errno.ENOSPC
    assert list(path.parent.iterdir()) == []


def test_locked_claim_times_out_and_worker_retries(data):
    path = data / DATABASE_NAME
    stop, handled = Event(), Event()
    errors = []

    def handle(_context):
        handled.set()

    def run():
        try:
            run_worker(path, "retrying-worker", handle, stop_event=stop, poll_s=0.01)
        except Exception as error:
            errors.append(error)

    with closing(connect(path)) as lock, closing(connect(path)) as contender:
        contender.execute("PRAGMA busy_timeout = 40")
        lock.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            SqliteWorkerQueue(contender).claim_next("contender", 30)
        thread = Thread(target=run, daemon=True)
        thread.start()
        try:
            assert not handled.wait(0.35)
            assert thread.is_alive()
            lock.rollback()
            assert handled.wait(5)
        finally:
            stop.set()
            thread.join(5)
    assert not thread.is_alive() and not errors


def test_ops_init_creates_migrated_database_idempotently(tmp_path):
    import subprocess
    import sys

    from aeroforge.infrastructure.db import LATEST_SCHEMA_VERSION

    data_dir = tmp_path / "fresh"
    for _ in range(2):
        out = subprocess.run(
            [sys.executable, "-m", "aeroforge.ops", "init", "--data-dir", str(data_dir)],
            check=True, capture_output=True, text=True,
        )
        assert f'"schema_version": {LATEST_SCHEMA_VERSION}' in out.stdout
    health = subprocess.run(
        [sys.executable, "-m", "aeroforge.ops", "health", "--data-dir", str(data_dir)],
        capture_output=True, text=True,
    )
    assert health.returncode == 0, health.stderr
