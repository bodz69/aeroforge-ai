"""Filesystem and database helpers for operational commands."""

import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def checked_path(path: str | Path) -> Path:
    absolute = Path(os.path.abspath(path))
    if absolute != Path(os.path.realpath(absolute)):
        raise ValueError(f"Symlink in path: {absolute}")
    return absolute


def fsync_path(path: Path, *, directory: bool = False) -> None:
    flags = os.O_RDONLY | os.O_NOFOLLOW
    if directory:
        flags |= os.O_DIRECTORY
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def record_event(connection: sqlite3.Connection, event: str, when: str) -> None:
    if connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'ops_history'").fetchone():
        connection.execute(
            """
            INSERT INTO ops_history (event, completed_at) VALUES (?, ?)
            ON CONFLICT(event) DO UPDATE SET completed_at = MAX(completed_at, excluded.completed_at)
            """,
            (event, when),
        )


def read_db(path: Path, *, immutable: bool = False) -> sqlite3.Connection:
    uri = path.as_uri() + ("?mode=ro&immutable=1" if immutable else "?mode=ro")
    return sqlite3.connect(uri, uri=True, isolation_level=None)
