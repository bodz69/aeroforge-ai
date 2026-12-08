"""Worker startup reconciliation and graceful shutdown."""

import os
import signal
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from threading import Event, current_thread, main_thread
from time import monotonic

from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import LATEST_SCHEMA_VERSION, schema_version
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.ops._storage import checked_path, fsync_path


def validate_artifact_root(data_dir: str | Path) -> None:
    root = checked_path(data_dir)
    cas = checked_path(root / "cas" / "sha256")
    cas.mkdir(parents=True, exist_ok=True)
    for path in (root, cas.parent, cas):
        if not path.is_dir() or not os.access(path, os.R_OK | os.W_OK | os.X_OK):
            raise PermissionError(f"Artifact directory requires read, write and search permissions: {path}")


def startup(queue: SqliteWorkerQueue, data_dir: str | Path) -> None:
    try:
        version = schema_version(queue.connection)
    except sqlite3.OperationalError as error:
        if "no such table: schema_version" not in str(error):
            raise
        version = 0
    if version != LATEST_SCHEMA_VERSION:
        raise ValueError(f"Database schema version {version}; expected {LATEST_SCHEMA_VERSION}")
    queue.reap_expired(resume_retryable=False)
    validate_artifact_root(data_dir)
    queue.reap_expired()
    queue.quarantine_inconsistent()
    queue.finalize_pending_uav_verifications(FileSystemCAS(data_dir))


@contextmanager
def stop_on_sigterm(stop: Event) -> Iterator[None]:
    """Convert SIGTERM to a cooperative stop when the worker owns the main thread."""
    if current_thread() is not main_thread():
        yield
        return
    previous = signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def cancellation_deadline(cancel: Event, grace_s: float) -> float:
    cancel.set()
    return monotonic() + grace_s


def flush_shutdown(database: str | Path) -> None:
    path = Path(database)
    if str(database) == ":memory:":
        return
    # SQLite FULL syncs every commit. CAS publication syncs bytes and directory entries.
    with suppress(FileNotFoundError):
        fsync_path(path.with_name(path.name + "-wal"))
    fsync_path(path)
    fsync_path(path.parent, directory=True)


def database_busy(error: sqlite3.OperationalError) -> bool:
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF
    return code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
