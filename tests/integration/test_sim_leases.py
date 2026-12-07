from contextlib import closing

import pytest

from aeroforge.domain.uav import SimulatorBusy, StaleSimulatorLease
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases


def test_simulator_lease_is_exclusive_and_fenced_across_connections(tmp_path):
    db = tmp_path / "simulator.sqlite"
    now = 100
    resource = "host:14540"
    with closing(connect(db)) as one, closing(connect(db)) as two:
        migrate(one)
        leases = SqliteSimulatorLeases(one, clock=lambda: now)
        competitor = SqliteSimulatorLeases(two, clock=lambda: now)
        first = leases.acquire(resource, "first", "af-sitl-first", 10)
        with pytest.raises(SimulatorBusy):
            competitor.acquire(resource, "second", "af-sitl-second", 10)
        assert leases.stop_allowed(resource, "first", first.fencing_token)
        assert not leases.stop_allowed(resource, "second", first.fencing_token)
        assert not leases.stop_allowed(resource, "first", first.fencing_token + 1)

        now = 105
        renewed = leases.renew(first, 10)
        assert renewed.lease_until == 115
        assert renewed.fencing_token == first.fencing_token
        now = 110
        with pytest.raises(SimulatorBusy):
            competitor.acquire(resource, "second", "af-sitl-second", 10)
        now = 115
        assert not leases.stop_allowed(resource, "first", first.fencing_token)
        second = competitor.acquire(resource, "first", "af-sitl-next", 10)
        assert second.fencing_token == first.fencing_token + 1
        assert not leases.stop_allowed(resource, "first", first.fencing_token)
        assert leases.stop_allowed(resource, "first", second.fencing_token)
        with pytest.raises(StaleSimulatorLease):
            leases.release(first)
        with pytest.raises(StaleSimulatorLease):
            leases.renew(first, 10)

        competitor.release(second)
        assert not leases.stop_allowed(resource, "first", second.fencing_token)
        third = leases.acquire(resource, "third", "af-sitl-third", 10)
        assert third.fencing_token == second.fencing_token + 1
        assert one.execute("SELECT container_name FROM sim_leases").fetchone() == ("af-sitl-third",)

        migrate(one, target_version=7)
        assert one.execute("SELECT name FROM sqlite_schema WHERE name='sim_leases'").fetchone() is None
        migrate(one)
        assert one.execute("SELECT COUNT(*) FROM sim_leases").fetchone() == (0,)
