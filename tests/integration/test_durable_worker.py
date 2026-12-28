import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from select import select
from threading import Barrier, Event, Thread
from time import monotonic, sleep, time

import pytest

from aeroforge.application.tasks import TaskService
from aeroforge.domain.task import InvalidTransition, StaleLease, TaskState
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.workers.runner import run_worker


def add_task(connection, task_id, *, available_at=0, max_attempts=3):
    connection.execute(
        """
        INSERT INTO tasks (id, project_id, requirement_version_id, idempotency_key, available_at, max_attempts)
        VALUES (?, 'project', 'req', ?, ?, ?)
        """,
        (task_id, task_id, available_at, max_attempts),
    )
    TaskService(SqliteWorkerQueue(connection)).change_state(task_id, TaskState.READY, "operator")


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "worker.sqlite3"
    with closing(connect(path)) as connection:
        migrate(connection)
        connection.execute("INSERT INTO projects VALUES ('project')")
        connection.execute("INSERT INTO requirement_versions VALUES ('req', 'project', 1, 'digest')")
        add_task(connection, "task")
        yield path, connection


def test_two_connections_race_for_one_lease(database):
    path, connection = database
    gate = Barrier(2, timeout=5)

    def claim(worker_id):
        with closing(connect(path)) as worker_connection:
            gate.wait()
            return SqliteWorkerQueue(worker_connection).claim_next(worker_id, 10)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.map(claim, ["first", "second"])
    assert (first is None) != (second is None)
    winner = first or second
    assert winner.task_id == "task"
    assert connection.execute("SELECT lease_owner, fencing_token, attempt FROM tasks").fetchone() == (
        winner.worker_id, 1, 1,
    )
    assert connection.execute("SELECT task_id, attempt FROM task_attempts").fetchall() == [("task", 1)]
    assert connection.execute("SELECT COUNT(*) FROM audit_events WHERE to_state = 'LEASED'").fetchone() == (1,)
    assert connection.execute(
        "SELECT COUNT(*) FROM outbox WHERE json_extract(payload_json, '$.to_state') = 'LEASED'"
    ).fetchone() == (1,)


def test_expired_and_replaced_leases_cannot_write(database):
    _, connection = database
    now = 100
    queue = SqliteWorkerQueue(connection, lambda: now)
    old = queue.claim_next("worker", 5)
    queue.start(old)
    with pytest.raises(InvalidTransition):
        TaskService(queue).change_state("task", TaskState.VERIFYING, "unfenced")
    with pytest.raises(StaleLease):
        queue.heartbeat(replace(old, worker_id="wrong-owner"))
    now = 106
    with pytest.raises(StaleLease):
        queue.complete(old)
    assert queue.reap_expired(now) == 1
    assert queue.get("task").state is TaskState.READY
    current = queue.claim_next("worker", 5)
    assert current.token == old.token + 1
    queue.start(current)
    changes = connection.total_changes
    for command in (queue.heartbeat, queue.start, queue.complete, queue.finish, queue.interrupt):
        with pytest.raises(StaleLease):
            command(old)
    with pytest.raises(StaleLease):
        queue.record_effect("task", "effect", old.token)
    assert connection.total_changes == changes
    assert queue.complete(current).state is TaskState.VERIFYING


def test_backoff_then_dead_letter(database):
    _, connection = database
    now = 100
    queue = SqliteWorkerQueue(connection, lambda: now)
    add_task(connection, "future", available_at=200)
    for attempt, delay in enumerate((1, 2), start=1):
        lease = queue.claim_next("worker", 10)
        assert (lease.task_id, lease.token) == ("task", attempt)
        queue.start(lease)
        assert queue.finish(lease, "retry me").state is TaskState.RETRY_WAIT
        assert connection.execute("SELECT available_at FROM tasks WHERE id = 'task'").fetchone() == (now + delay,)
        assert queue.reap_expired(now + delay - 0.1) == 0
        assert queue.claim_next("worker", 10) is None
        now += delay
        assert queue.reap_expired(now) == 1
    lease = queue.claim_next("worker", 10)
    queue.start(lease)
    assert queue.finish(lease, "final error").state is TaskState.DEAD_LETTER
    assert connection.execute("SELECT last_error FROM tasks WHERE id = 'task'").fetchone() == ("final error",)
    assert queue.reap_expired(now + 100) == 0
    assert queue.claim_next("worker", 10) is None


def test_simulator_contention_sends_worker_task_to_retry_wait(database):
    path, connection = database
    connection.execute("UPDATE tasks SET max_attempts = 1")
    SqliteSimulatorLeases(connection).acquire("host", "active", "af-sitl-active", 30)
    stop = Event()

    def handler(context):
        with closing(connect(context.database)) as worker_connection:
            SqliteSimulatorLeases(worker_connection).acquire("host", "waiting", "af-sitl-waiting", 30)

    worker = Thread(target=run_worker, args=(path, "worker", handler), kwargs={"stop_event": stop})
    worker.start()
    try:
        deadline = monotonic() + 5
        while SqliteWorkerQueue(connection).get("task").state is not TaskState.RETRY_WAIT:
            assert monotonic() < deadline
            sleep(0.01)
        (error,) = connection.execute("SELECT last_error FROM tasks").fetchone()
        assert "is busy" in error
    finally:
        stop.set()
        worker.join(5)
    assert not worker.is_alive()


def test_expired_running_task_fails_when_attempts_exhausted(database):
    _, connection = database
    connection.execute("UPDATE tasks SET max_attempts = 1")
    queue = SqliteWorkerQueue(connection, lambda: 100)
    lease = queue.claim_next("worker", 5)
    queue.start(lease)
    assert queue.reap_expired(106) == 1
    assert queue.get("task").state is TaskState.FAILED
    assert connection.execute("SELECT to_state FROM audit_events ORDER BY id DESC LIMIT 2").fetchall() == [
        ("FAILED",), ("INTERRUPTED",),
    ]


_CRASH_WORKER = """
import signal
import sys

from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue

queue = SqliteWorkerQueue(connect(sys.argv[1]))
lease = queue.claim_next("crashed", 30)
if sys.argv[2] != "lease":
    queue.start(lease)
    def apply(db):
        db.execute("INSERT INTO example_effect VALUES (1)")
        if sys.argv[2] == "effect-before-commit":
            print("ready to kill", flush=True)
            signal.pause()
    queue.record_effect(lease.task_id, "counter", lease.token, apply=apply)
print("ready to kill", flush=True)
signal.pause()
"""


@pytest.mark.parametrize("crash_point", ["lease", "effect", "effect-before-commit"])
def test_sigkill_and_recovery(database, crash_point):
    path, connection = database
    connection.execute("CREATE TABLE example_effect (value INTEGER NOT NULL)")
    with subprocess.Popen(
        [sys.executable, "-c", _CRASH_WORKER, str(path), crash_point],
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            assert select([process.stdout], [], [], 5)[0]
            assert process.stdout.readline().strip() == "ready to kill"
        finally:
            process.kill()
        assert process.wait(timeout=5) == -signal.SIGKILL

    queue = SqliteWorkerQueue(connection)
    assert queue.get("task").state is (TaskState.LEASED if crash_point == "lease" else TaskState.RUNNING)
    assert queue.reap_expired(time() + 31) == 1
    assert queue.get("task").state is TaskState.READY
    second = queue.claim_next("replacement", 30)
    queue.start(second)
    effect = queue.record_effect(
        "task", "counter", second.token,
        apply=lambda db: db.execute("INSERT INTO example_effect VALUES (1)"),
    )
    assert effect.token == (1 if crash_point == "effect" else second.token)
    assert queue.record_effect("task", "counter", second.token) == effect
    assert queue.complete(second).state is TaskState.VERIFYING
    assert connection.execute("SELECT value FROM example_effect").fetchall() == [(1,)]
    assert connection.execute(
        "SELECT COUNT(*) FROM task_attempts WHERE finished_at IS NOT NULL"
    ).fetchone() == (2,)


def wait_until(predicate):
    deadline = monotonic() + 5
    while not predicate():
        assert monotonic() < deadline
        sleep(0.01)


def test_worker_runs_handler_and_hands_off_for_verification(database):
    path, connection = database
    stop = Event()

    def handler(context):
        context.record_effect("processed")

    queue = SqliteWorkerQueue(connection)
    with ThreadPoolExecutor(max_workers=1) as executor:
        worker = executor.submit(run_worker, path, "worker", handler, stop_event=stop, poll_s=0.01)
        try:
            wait_until(lambda: queue.get("task").state is TaskState.VERIFYING)
        finally:
            stop.set()
        worker.result(timeout=5)
    assert connection.execute("SELECT task_id, idempotency_key, fencing_token FROM task_effects").fetchall() == [
        ("task", "processed", 1),
    ]


def test_running_attempt_survives_a_busy_database(database):
    path, connection = database
    stop = Event()

    def hold(locked, seconds):
        with closing(connect(path)) as other:
            other.execute("BEGIN IMMEDIATE")
            locked.set()
            sleep(seconds)
            other.execute("ROLLBACK")

    def handler(context):
        sleep(0.8)
        hold(Event(), 0.7)  # Blocks the heartbeat due after one second.
        locked = Event()
        Thread(target=hold, args=(locked, 0.6)).start()  # Blocks the final state change.
        assert locked.wait(5)

    queue = SqliteWorkerQueue(connection)
    with ThreadPoolExecutor(max_workers=1) as executor:
        worker = executor.submit(run_worker, path, "worker", handler, stop_event=stop, lease_s=3, poll_s=0.01)
        try:
            wait_until(lambda: worker.done() or queue.get("task").state is TaskState.VERIFYING)
        finally:
            stop.set()
        worker.result(timeout=5)
    assert queue.get("task").state is TaskState.VERIFYING


def test_worker_heartbeat_and_cancel(database):
    path, connection = database
    started = Event()
    observed_cancel = Event()
    stop = Event()

    def handler(context):
        started.set()
        if context.stop_requested.wait(5):
            observed_cancel.set()

    thread = Thread(target=run_worker, args=(path, "worker", handler), kwargs={
        "stop_event": stop, "lease_s": 0.6, "poll_s": 0.01,
    })
    thread.start()
    queue = SqliteWorkerQueue(connection)
    try:
        assert started.wait(5)
        expiry = connection.execute("SELECT lease_until FROM tasks").fetchone()[0]
        wait_until(lambda: connection.execute("SELECT lease_until FROM tasks").fetchone()[0] > expiry)
        assert queue.request_cancel("task").state is TaskState.CANCELLING
        assert observed_cancel.wait(5)
        wait_until(lambda: queue.get("task").state is TaskState.CANCELLED)
        assert queue.request_cancel("task").state is TaskState.CANCELLED
        add_task(connection, "pending", available_at=time() + 60)
        assert queue.request_cancel("pending").state is TaskState.CANCELLED
    finally:
        stop.set()
        thread.join(6)
    assert not thread.is_alive()


def test_graceful_stop_interrupts_running_and_stops_claiming(database):
    path, connection = database
    add_task(connection, "next")
    started = Event()
    stop = Event()
    release_handler = Event()

    def handler(context):
        started.set()
        release_handler.wait(5)

    thread = Thread(target=run_worker, args=(path, "worker", handler), kwargs={
        "stop_event": stop, "lease_s": 1, "shutdown_grace_s": 0.05,
    })
    thread.start()
    try:
        assert started.wait(5)
        stop.set()
        thread.join(2)
        assert not thread.is_alive()
        queue = SqliteWorkerQueue(connection)
        assert queue.get("task").state is TaskState.INTERRUPTED
        assert queue.get("next").state is TaskState.READY
        assert connection.execute("SELECT attempt FROM tasks WHERE id = 'next'").fetchone() == (0,)
        assert queue.reap_expired() == 1
        assert queue.get("task").state is TaskState.READY
    finally:
        stop.set()
        release_handler.set()
        thread.join(6)
