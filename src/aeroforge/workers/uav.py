"""Bind a standalone Core attempt to a simulator lease."""

import asyncio
import json
from contextlib import closing, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from aeroforge.application.core_admission import Admitted
from aeroforge.domain.uav import StaleSimulatorLease, canonical_contract_json
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases
from aeroforge.workers.runner import HandlerContext


async def run_uav_attempt(
    context: HandlerContext, experiment: Admitted, out: Path, run_id: str, resource: str,
) -> dict[str, object]:
    def execute() -> dict[str, object]:
        with closing(connect(context.database)) as connection, TemporaryDirectory() as directory:
            contract = Path(directory) / "contract.json"
            contract.write_bytes(canonical_contract_json(experiment.data))
            leases = SqliteSimulatorLeases(connection)
            lease = leases.acquire(resource, run_id, f"af-core-{run_id}", 30)

            def renew() -> None:
                nonlocal lease
                if context.stop_requested.is_set():
                    raise InterruptedError("Stopped")
                lease = leases.renew(lease, 30)

            try:
                CoreExecutor().execute(contract, out, run_id=run_id, token=lease.fencing_token,
                                       deadline=monotonic()+experiment.max_duration_s+60, heartbeat=renew)
                manifest: dict[str, object] = json.loads((out / "manifest.json").read_bytes())
                return manifest
            finally:
                with suppress(StaleSimulatorLease):
                    leases.release(lease)

    return await asyncio.to_thread(execute)
