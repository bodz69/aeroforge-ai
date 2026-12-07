"""Exclusive, expiring simulator leases with per-resource fencing tokens."""

import math
import sqlite3
from collections.abc import Callable
from time import time

from aeroforge.domain.uav import SimulatorBusy, SimulatorLease, StaleSimulatorLease
from aeroforge.infrastructure.db import write_transaction

_CURRENT = "resource = ? AND owner = ? AND fencing_token = ? AND lease_until > ?"


class SqliteSimulatorLeases:
    def __init__(self, connection: sqlite3.Connection, *, clock: Callable[[], float] = time) -> None:
        self.connection = connection
        self.clock = clock

    def acquire(self, resource: str, owner: str, container_name: str, lease_s: float) -> SimulatorLease:
        if not all((resource, owner, container_name)):
            raise ValueError("Resource, owner and container name are required")
        with write_transaction(self.connection):
            now = self.clock()
            until = self._deadline(now, lease_s)
            row = self.connection.execute(
                """
                INSERT INTO sim_leases (resource, owner, container_name, lease_until, fencing_token)
                VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(resource) DO UPDATE SET owner = excluded.owner,
                    container_name = excluded.container_name, lease_until = excluded.lease_until,
                    fencing_token = sim_leases.fencing_token + 1
                WHERE sim_leases.lease_until <= ?
                RETURNING fencing_token
                """,
                (resource, owner, container_name, until, now),
            ).fetchone()
            if row is None:
                raise SimulatorBusy(f"Simulator resource {resource!r} is busy")
            return SimulatorLease(resource, owner, container_name, until, int(row[0]))

    def renew(self, lease: SimulatorLease, lease_s: float) -> SimulatorLease:
        with write_transaction(self.connection):
            now = self.clock()
            until = self._deadline(now, lease_s)
            self._update(lease, now, until)
            return SimulatorLease(lease.resource, lease.owner, lease.container_name, until, lease.fencing_token)

    def release(self, lease: SimulatorLease) -> None:
        with write_transaction(self.connection):
            now = self.clock()
            # Keep the row so every subsequent acquisition advances the token.
            self._update(lease, now, now)

    def stop_allowed(self, resource: str, owner: str, token: int) -> bool:
        return self.connection.execute(
            f"SELECT 1 FROM sim_leases WHERE {_CURRENT}", (resource, owner, token, self.clock()),
        ).fetchone() is not None

    def _update(self, lease: SimulatorLease, now: float, until: float) -> None:
        result = self.connection.execute(
            f"UPDATE sim_leases SET lease_until = ? WHERE {_CURRENT}",
            (until, lease.resource, lease.owner, lease.fencing_token, now),
        )
        if result.rowcount != 1:
            raise StaleSimulatorLease(f"Simulator lease for {lease.resource!r} is stale")

    @staticmethod
    def _deadline(now: float, lease_s: float) -> float:
        until = now + lease_s
        if not math.isfinite(until) or until <= now:
            raise ValueError("Simulator lease duration must provide a finite future deadline")
        return until
