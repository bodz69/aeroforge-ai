"""Collect operational health for the local AeroForge data directory."""

import os
import shutil
import sqlite3
import urllib.request
from contextlib import closing
from pathlib import Path
from threading import Thread
from time import time

from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.ops._storage import checked_path, read_db
from aeroforge.ops.backup import DATABASE_NAME


def _model_reachable(url: str) -> bool:
    reachable = False

    def probe() -> None:
        nonlocal reachable
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                reachable = 200 <= response.status < 400
        except Exception:
            pass

    thread = Thread(target=probe, name="aeroforge-health-model", daemon=True)
    thread.start()
    thread.join(2)
    return reachable


def _database_health(connection: sqlite3.Connection, now: float) -> dict[str, object]:
    (journal_mode,) = connection.execute("PRAGMA journal_mode").fetchone()
    db_ok = connection.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    (depth, oldest) = connection.execute(
        """
        SELECT COUNT(*), MIN(COALESCE(
            unixepoch((SELECT MAX(created_at) FROM audit_events
                       WHERE task_id = tasks.id AND to_state = 'READY')),
            NULLIF(available_at, 0)))
        FROM tasks WHERE state = 'READY'
        """,
    ).fetchone()
    workers = [
        {"worker_id": owner, "lease_until": expiry}
        for owner, expiry in connection.execute(
            """
            SELECT lease_owner, MAX(lease_until) FROM tasks
            WHERE lease_owner IS NOT NULL AND state IN ('LEASED', 'RUNNING', 'CANCELLING')
            GROUP BY lease_owner ORDER BY lease_owner
            """,
        )
    ]
    simulators = [
        {"resource": resource, "owner": owner, "lease_until": expiry}
        for resource, owner, expiry in connection.execute(
            "SELECT resource, owner, lease_until FROM sim_leases WHERE lease_until > ? ORDER BY resource",
            (now,),
        )
    ]
    history = dict(connection.execute("SELECT event, completed_at FROM ops_history"))
    (last_backup,) = connection.execute("SELECT unixepoch(?)", (history.get("backup"),)).fetchone()
    return {
        "db": {"ok": db_ok, "journal_mode": journal_mode},
        "queue": {"depth": depth, "oldest_ready_age_s": max(0, now - oldest) if oldest is not None else None},
        "worker_heartbeats": workers,
        "simulator_leases": simulators,
        "last_backup_age_s": max(0, now - last_backup) if last_backup is not None else None,
        "last_successful_restore_test_at": history.get("restore_test"),
    }


def health(data_dir: str | Path, *, database: str | Path | None = None) -> dict[str, object]:
    data = checked_path(data_dir)
    db_path = checked_path(database if database is not None else data / DATABASE_NAME)
    report: dict[str, object] = {}
    try:
        with closing(read_db(db_path)) as connection:
            report.update(_database_health(connection, time()))
    except sqlite3.Error as error:
        report["db"] = {"ok": False, "error": str(error)}
    try:
        usage = shutil.disk_usage(data)
        fraction = usage.free / usage.total if usage.total else 0
        report["disk"] = {"free_bytes": usage.free, "free_percent": fraction * 100, "warn": fraction < 0.1}
    except OSError as error:
        report["disk"] = {"error": str(error)}
    model_url = os.environ.get("AEROFORGE_OLLAMA_URL")
    report["model"] = {"reachable": _model_reachable(model_url)} if model_url else None
    return report


def watchdog(data_dir: str | Path, *, database: str | Path | None = None) -> dict[str, object]:
    report = health(data_dir, database=database)
    path = checked_path(database if database is not None else Path(data_dir) / DATABASE_NAME)
    try:
        if not path.is_file():
            raise FileNotFoundError(path)
        with closing(connect(path)) as connection:
            queue = SqliteWorkerQueue(connection)
            report["reaped"] = queue.reap_expired()
            report["finalized"] = queue.finalize_pending_uav_verifications(FileSystemCAS(data_dir))
    except (OSError, sqlite3.Error) as error:
        report["reaper_error"] = str(error)
    return report
