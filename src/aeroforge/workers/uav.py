"""Bind a worker's SITL attempt to the simulator's fenced lease."""

from contextlib import closing, suppress
from pathlib import Path

from aeroforge.application.uav_admission import AdmittedExperiment
from aeroforge.domain.uav import StaleSimulatorLease
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases
from aeroforge.uav_runner.runner import run_experiment
from aeroforge.workers.runner import HandlerContext


async def run_uav_attempt(
    context: HandlerContext, experiment: AdmittedExperiment, out: Path, run_id: str, resource: str,
) -> dict[str, object]:
    with closing(connect(context.database)) as connection:
        leases = SqliteSimulatorLeases(connection)
        # Cover the whole bounded mission and its container/SDK cleanup.
        lease = leases.acquire(resource, run_id, f"af-sitl-{run_id}", experiment.policy.max_duration_s + 60)
        try:
            return await run_experiment(
                experiment, out, run_id, lease.fencing_token,
                stop_allowed=lambda owner, token: leases.stop_allowed(resource, owner, token),
                cancelled=context.stop_requested.is_set,
            )
        finally:
            with suppress(StaleSimulatorLease):
                leases.release(lease)
