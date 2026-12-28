"""Run task handlers with renewable leases and cooperative cancellation."""

import math
import sqlite3
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import closing, suppress
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Thread
from time import monotonic

from aeroforge.application.tasks import TaskReason
from aeroforge.application.uav_admission import AdmissionRejected
from aeroforge.domain.task import Lease, RecordedEffect, StaleLease, TaskState
from aeroforge.domain.uav import SimulatorBusy
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.ops.lifecycle import (
    cancellation_deadline,
    database_busy,
    flush_shutdown,
    startup,
    stop_on_sigterm,
)


@dataclass(frozen=True, slots=True)
class HandlerContext:
    database: str | Path
    lease: Lease
    stop_requested: Event
    data_dir: str | Path | None = None

    def record_effect(
        self,
        idempotency_key: str,
        *,
        apply: Callable[[sqlite3.Connection], None] | None = None,
    ) -> RecordedEffect:
        """Deduplicate a local effect. External services must honor the same idempotency key."""
        with closing(connect(self.database)) as connection:
            return SqliteWorkerQueue(connection).record_effect(
                self.lease.task_id, idempotency_key, self.lease.token, apply=apply,
            )


def run_worker(
    database: str | Path,
    worker_id: str,
    handler: Callable[[HandlerContext], None],
    *,
    stop_event: Event | None = None,
    lease_s: float = 30,
    poll_s: float = 0.25,
    shutdown_grace_s: float = 1,
    data_dir: str | Path | None = None,
) -> None:
    """Run until stop_event is set. Handlers should stop when their context event is set."""
    if (
        not worker_id or not math.isfinite(lease_s) or lease_s <= 0
        or not math.isfinite(poll_s) or poll_s <= 0
        or not math.isfinite(shutdown_grace_s) or shutdown_grace_s < 0
    ):
        raise ValueError("Worker ID and valid lease, poll, and shutdown intervals are required")
    stop = stop_event if stop_event is not None else Event()
    root = data_dir if data_dir is not None else Path(database).parent
    cas = FileSystemCAS(root)
    with stop_on_sigterm(stop), closing(connect(database)) as connection:
        connection.execute("PRAGMA busy_timeout = 250")
        queue = SqliteWorkerQueue(connection)
        try:
            while not stop.is_set():
                try:
                    startup(queue, root)
                    break
                except sqlite3.OperationalError as error:
                    if not database_busy(error):
                        raise
                    stop.wait(poll_s)
            while not stop.is_set():
                try:
                    queue.reap_expired()
                    if stop.is_set():
                        break
                    lease = queue.claim_next(worker_id, lease_s)
                except sqlite3.OperationalError as error:
                    if not database_busy(error):
                        raise
                    stop.wait(poll_s)
                    continue
                if lease is None:
                    stop.wait(poll_s)
                    continue
                with suppress(StaleLease):
                    if stop.is_set():
                        queue.interrupt(lease)
                        break
                    queue.start(lease)
                    context = HandlerContext(database, lease, Event(), root)
                    try:
                        _run_attempt(queue, context, handler, stop, shutdown_grace_s, cas)
                    finally:
                        connection.execute("PRAGMA busy_timeout = 250")
        finally:
            if stop.is_set():
                flush_shutdown(database)


def _run_attempt(
    queue: SqliteWorkerQueue,
    context: HandlerContext,
    handler: Callable[[HandlerContext], None],
    stop: Event,
    grace_s: float,
    cas: FileSystemCAS,
) -> None:
    outcome: Future[None] = Future()
    heartbeat_outcome: Future[None] = Future()
    finished = Event()
    cancel_requested = Event()
    stop_heartbeat = Event()
    interval = min(context.lease.duration_s / 3, 1.0)

    def handle() -> None:
        try:
            handler(context)
        except BaseException as error:
            outcome.set_exception(error)
        else:
            outcome.set_result(None)
        finally:
            finished.set()

    def renew() -> None:
        try:
            with closing(connect(context.database)) as connection:
                connection.execute("PRAGMA busy_timeout = 250")
                heartbeat_queue = SqliteWorkerQueue(connection)
                renewed = monotonic()
                while not stop_heartbeat.is_set():
                    try:
                        cancelled = heartbeat_queue.heartbeat(context.lease)
                        renewed = monotonic()
                    except sqlite3.OperationalError as error:
                        # Another writer can hold the database for a moment. The lease outlives a few missed beats.
                        if not database_busy(error) or monotonic() - renewed > context.lease.duration_s / 2:
                            raise
                        cancelled = False
                    if cancelled:
                        cancel_requested.set()
                        context.stop_requested.set()
                    stop_heartbeat.wait(interval)
        except BaseException as error:
            heartbeat_outcome.set_exception(error)
            context.stop_requested.set()

    heartbeat_thread = Thread(target=renew, name="aeroforge-heartbeat", daemon=True)
    heartbeat_thread.start()
    Thread(target=handle, name="aeroforge-handler", daemon=True).start()
    stop_deadline: float | None = None
    try:
        while True:
            stopping = stop.is_set()
            if not stopping and heartbeat_outcome.done():
                heartbeat_outcome.result()
            if stopping or cancel_requested.is_set():
                if stop_deadline is None:
                    stop_deadline = cancellation_deadline(context.stop_requested, grace_s)
                if monotonic() >= stop_deadline:
                    break
            if finished.wait(min(interval, 0.05)):
                break
        if stop.is_set():
            queue.interrupt(context.lease)
            return
        if heartbeat_outcome.done():
            heartbeat_outcome.result()
        error = outcome.exception() if outcome.done() else None
        queue.connection.execute("PRAGMA busy_timeout = 5000")  # The result of a finished attempt is worth a wait.
        if error is not None and not isinstance(error, Exception):
            queue.interrupt(context.lease)
            raise error
        if isinstance(error, AdmissionRejected):
            task = queue.finish(context.lease, terminal_failure=TaskReason(error.code, str(error)))
        else:
            task = queue.finish(
                context.lease, None if error is None else str(error),
                resource_busy=isinstance(error, SimulatorBusy),
            )
    finally:
        context.stop_requested.set()
        stop_heartbeat.set()
        heartbeat_thread.join()
    if task.state is TaskState.VERIFYING:
        queue.finalize_uav_verification(task.id, cas, token=context.lease.token)


def main() -> None:
    """Run a configured application handler from a user service."""
    import argparse
    import os
    from importlib import import_module
    from socket import gethostname

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(os.getenv("AEROFORGE_DATA_DIR", "var")))
    parser.add_argument("--database", type=Path)
    parser.add_argument("--handler", default=os.getenv("AEROFORGE_WORKER_HANDLER"), help="module:callable")
    parser.add_argument("--worker-id", default=f"{gethostname()}:{os.getpid()}")
    args = parser.parse_args()
    module, _, attribute = (args.handler or "").partition(":")
    if not module or not attribute:
        parser.error("Set AEROFORGE_WORKER_HANDLER or --handler to module:callable")
    handler = getattr(import_module(module), attribute)
    if not callable(handler):
        parser.error("Worker handler must be callable")
    run_worker(
        args.database or args.data_dir / "state.sqlite3", args.worker_id, handler, data_dir=args.data_dir,
    )


if __name__ == "__main__":
    main()
