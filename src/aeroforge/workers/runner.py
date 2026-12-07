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

from aeroforge.domain.task import Lease, RecordedEffect, StaleLease
from aeroforge.domain.uav import SimulatorBusy
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue


@dataclass(frozen=True, slots=True)
class HandlerContext:
    database: str | Path
    lease: Lease
    stop_requested: Event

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
) -> None:
    """Run until stop_event is set. Handlers should stop when their context event is set."""
    if (
        not worker_id or not math.isfinite(lease_s) or lease_s <= 0
        or not math.isfinite(poll_s) or poll_s <= 0
        or not math.isfinite(shutdown_grace_s) or shutdown_grace_s < 0
    ):
        raise ValueError("Worker ID and valid lease, poll, and shutdown intervals are required")
    stop = stop_event if stop_event is not None else Event()
    with closing(connect(database)) as connection:
        migrate(connection)
        queue = SqliteWorkerQueue(connection)
        while not stop.is_set():
            queue.reap_expired()
            if stop.is_set():
                break
            lease = queue.claim_next(worker_id, lease_s)
            if lease is None:
                stop.wait(poll_s)
                continue
            with suppress(StaleLease):
                if stop.is_set():
                    queue.interrupt(lease)
                    break
                queue.start(lease)
                _run_attempt(queue, HandlerContext(database, lease, Event()), handler, stop, shutdown_grace_s)


def _run_attempt(
    queue: SqliteWorkerQueue,
    context: HandlerContext,
    handler: Callable[[HandlerContext], None],
    stop: Event,
    grace_s: float,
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
                heartbeat_queue = SqliteWorkerQueue(connection)
                while not stop_heartbeat.is_set():
                    if heartbeat_queue.heartbeat(context.lease):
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
            if heartbeat_outcome.done():
                heartbeat_outcome.result()
            stopping = stop.is_set()
            if stopping:
                context.stop_requested.set()
            if stopping or cancel_requested.is_set():
                if stop_deadline is None:
                    stop_deadline = monotonic() + grace_s
                if monotonic() >= stop_deadline:
                    break
            if finished.wait(min(interval, 0.05)):
                break
        if heartbeat_outcome.done():
            heartbeat_outcome.result()
        if stop.is_set():
            queue.interrupt(context.lease)
        elif not outcome.done():
            queue.finish(context.lease)
        else:
            error = outcome.exception()
            if error is not None and not isinstance(error, Exception):
                queue.interrupt(context.lease)
                raise error
            queue.finish(
                context.lease, None if error is None else str(error),
                resource_busy=isinstance(error, SimulatorBusy),
            )
    finally:
        context.stop_requested.set()
        stop_heartbeat.set()
        heartbeat_thread.join()
