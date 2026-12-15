import json
import select
import signal
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from aeroforge.application.tasks import TaskService
from aeroforge.domain.task import InvalidTransition, Task, TaskState
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository

TASK_IDS = ("task-1", "task-2", "task-3")


def seed(connection, *, task_ids=TASK_IDS[:1], state=TaskState.DRAFT, frozen=True):
    connection.execute("INSERT INTO projects (id) VALUES ('project-1')")
    connection.execute(
        """
        INSERT INTO requirement_versions (id, project_id, frozen, sha256)
        VALUES ('requirement-1', 'project-1', ?, ?)
        """,
        (frozen, "a" * 64),
    )
    connection.executemany(
        """
        INSERT INTO tasks (id, project_id, requirement_version_id, state, idempotency_key)
        VALUES (?, 'project-1', 'requirement-1', ?, ?)
        """,
        [(task_id, state, task_id) for task_id in task_ids],
    )


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "tasks.sqlite3"
    with closing(connect(path)) as connection:
        migrate(connection)
        yield path, connection


def audit_rows(connection):
    return connection.execute(
        "SELECT task_id, from_state, to_state, actor FROM audit_events ORDER BY id"
    ).fetchall()


def outbox_rows(connection):
    return connection.execute(
        "SELECT event_type, payload_json, dispatched_at FROM outbox ORDER BY id"
    ).fetchall()


def assert_outbox_matches_audit(connection, audits):
    outbox = outbox_rows(connection)
    assert len(outbox) == len(audits)
    for event, (task_id, before, after, actor) in zip(outbox, audits, strict=True):
        event_type, payload, dispatched_at = event
        assert event_type == "task.state_changed"
        assert dispatched_at is None
        assert json.loads(payload) == {
            "task_id": task_id, "from_state": before, "to_state": after, "actor": actor
        }


def test_change_state_commits_task_audit_and_outbox(database):
    path, connection = database
    seed(connection)
    service = TaskService(SqliteTaskRepository(connection))
    assert service.change_state("task-1", TaskState.READY, "operator") == Task(
        "task-1", TaskState.READY
    )

    with closing(connect(path)) as reader:
        assert SqliteTaskRepository(reader).get("task-1").state == TaskState.READY
        audits = audit_rows(reader)
        assert audits == [("task-1", "DRAFT", "READY", "operator")]
        assert_outbox_matches_audit(reader, audits)


def test_invalid_transition_has_no_writes(database):
    _, connection = database
    seed(connection)
    repository = SqliteTaskRepository(connection)
    with pytest.raises(InvalidTransition):
        TaskService(repository).change_state("task-1", TaskState.RUNNING, "operator")

    assert repository.get("task-1").state == TaskState.DRAFT
    assert audit_rows(connection) == outbox_rows(connection) == []


@pytest.mark.parametrize("state", [
    TaskState.DRAFT, TaskState.LEASED, TaskState.VERIFYING,
    TaskState.WAITING_APPROVAL, TaskState.RETRY_WAIT, TaskState.INTERRUPTED,
])
def test_ready_requires_frozen_requirement(database, state):
    _, connection = database
    seed(connection, state=state, frozen=False)
    repository = SqliteTaskRepository(connection)
    with pytest.raises(InvalidTransition, match="frozen requirement"):
        TaskService(repository).change_state("task-1", TaskState.READY, "operator")

    assert repository.get("task-1").state == state
    assert audit_rows(connection) == outbox_rows(connection) == []


def test_failure_after_state_update_rolls_back(database):
    path, connection = database
    seed(connection)
    connection.execute("""
        CREATE TRIGGER fail_outbox BEFORE INSERT ON outbox
        BEGIN
            SELECT RAISE(ABORT, 'injected outbox failure')
            WHERE (SELECT state FROM tasks WHERE id = 'task-1') = 'READY'
              AND EXISTS (SELECT 1 FROM audit_events WHERE task_id = 'task-1');
        END;
    """)

    with pytest.raises(sqlite3.IntegrityError, match="injected outbox failure"):
        TaskService(SqliteTaskRepository(connection)).change_state("task-1", TaskState.READY, "operator")

    with closing(connect(path)) as reader:
        assert SqliteTaskRepository(reader).get("task-1").state == TaskState.DRAFT
        assert audit_rows(reader) == outbox_rows(reader) == []


def test_migrate_up_down_up(database):
    _, connection = database
    assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
    assert connection.execute("PRAGMA synchronous").fetchone() == (2,)
    assert connection.execute("PRAGMA foreign_keys").fetchone() == (1,)
    assert connection.execute("PRAGMA busy_timeout").fetchone() == (5000,)
    migrate(connection, target_version=1)
    seed(connection)
    TaskService(SqliteTaskRepository(connection)).change_state("task-1", TaskState.READY, "operator")
    migrate(connection)
    migrations_dir = Path(__file__).resolve().parents[2] / "src/aeroforge/infrastructure/db/migrations"
    latest = len([p for p in migrations_dir.glob("[0-9][0-9][0-9]_*.sql") if not p.name.endswith(".down.sql")])
    assert connection.execute("SELECT version FROM schema_version ORDER BY version").fetchall() == [
        (version,) for version in range(1, latest + 1)
    ]
    assert connection.execute(
        "SELECT available_at, max_attempts, last_error, cancel_requested FROM tasks WHERE id = 'task-1'"
    ).fetchone() == (0, 3, None, 0)
    migrate(connection, target_version=1)
    assert connection.execute("SELECT version FROM schema_version").fetchall() == [(1,)]
    assert SqliteTaskRepository(connection).get("task-1").state == TaskState.READY

    migrate(connection, target_version=0)
    migrate(connection, target_version=0)
    assert connection.execute("SELECT version FROM schema_version").fetchall() == []
    assert connection.execute(
        "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT GLOB 'sqlite_*'"
    ).fetchall() == [("schema_version",)]

    migrate(connection)
    assert connection.execute("SELECT version FROM schema_version ORDER BY version").fetchall() == [(version,) for version in range(1, latest + 1)]
    assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)
    assert audit_rows(connection) == outbox_rows(connection) == []
    seed(connection)
    TaskService(SqliteTaskRepository(connection)).change_state("task-1", TaskState.READY, "operator")


def test_learning_migration_up_and_down(database):
    _, db = database
    names = {"learning_episodes", "aero_events", "aero_status", "eval_runs"}

    def tables():
        return {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}

    migrate(db, 10)
    assert not names & tables()
    migrate(db, 11)
    assert names <= tables()
    assert [row[2] for row in db.execute("PRAGMA index_info(learning_family_finished)")] == ["family", "finished_at"]
    db.execute("INSERT INTO aero_events (at, level, type, text) VALUES ('now', 'info', 'episode', 'ok')")
    for sql in (
        "DELETE FROM aero_events", "UPDATE aero_events SET text = 'changed'",
        "INSERT OR REPLACE INTO aero_events VALUES (1, 'now', 'warn', 'episode', 'changed', NULL)",
        "INSERT INTO aero_events (at, level, type, text) VALUES ('now', 'bad', 'episode', 'bad')",
        "INSERT INTO aero_status (id, mode, stages_json, updated_at) VALUES (2, 'IDLE', '[]', 'now')",
        "INSERT INTO aero_status (id, mode, stages_json, updated_at) VALUES (1, 'bad', '[]', 'now')",
    ):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(sql)
    migrate(db, 10)
    assert not names & tables()
    migrate(db)
    assert names <= tables()
    assert db.execute("SELECT count(*) FROM aero_events").fetchone() == (0,)


class CrashRepository(SqliteTaskRepository):
    changes = 0

    def record_state_change(self, before, after, actor):
        if self.changes == 24:
            print("state updated", flush=True)
            signal.pause()
        super().record_state_change(before, after, actor)
        self.changes += 1


def test_sigkill_mid_transition_keeps_database_consistent(tmp_path):
    path = tmp_path / "crash.sqlite3"
    with closing(connect(path)) as connection:
        migrate(connection)
        seed(connection, task_ids=TASK_IDS)

    with subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), str(path)],
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            assert child.stdout is not None
            assert select.select([child.stdout], [], [], 10)[0], "writer did not reach state update"
            assert child.stdout.readline() == "state updated\n"
            child.kill()
            assert child.wait(timeout=10) == -signal.SIGKILL
        finally:
            if child.poll() is None:
                child.kill()

    with closing(connect(path)) as recovered:
        assert recovered.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert recovered.execute("PRAGMA foreign_key_check").fetchall() == []
        audits = audit_rows(recovered)
        assert len(audits) == 24
        assert_outbox_matches_audit(recovered, audits)
        states = dict.fromkeys(TASK_IDS, TaskState.DRAFT)
        for task_id, before, after, _ in audits:
            assert states[task_id] == before
            states[task_id] = TaskState(after)
        assert dict(recovered.execute("SELECT id, state FROM tasks")) == states
        assert states == dict.fromkeys(TASK_IDS, TaskState.LEASED)


if __name__ == "__main__":
    with closing(connect(sys.argv[1])) as writer:
        service = TaskService(CrashRepository(writer))
        for target in (TaskState.READY, TaskState.LEASED) * 5:
            for task_id in TASK_IDS:
                service.change_state(task_id, target, "worker")
