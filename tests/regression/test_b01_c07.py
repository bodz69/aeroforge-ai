"""B01/C07: Two processes can concurrently acquire the same simulator lease."""

import subprocess
import sys
from contextlib import ExitStack, closing
from select import select

from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases

_WORKER = """
import sys

from contextlib import closing

from aeroforge.domain.uav import SimulatorBusy
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases

path, owner = sys.argv[1:]
with closing(connect(path)) as connection:
    leases = SqliteSimulatorLeases(connection)
    print("ready", flush=True)
    assert sys.stdin.readline() == "acquire\\n"
    try:
        lease = leases.acquire("host:14540", owner, f"af-sitl-{owner}", 60)
    except SimulatorBusy:
        print("busy")
    else:
        print(f"{lease.owner} {lease.fencing_token}")
"""


def test_simulator_lease_is_exclusive_between_processes(tmp_path):
    path = tmp_path / "simulator.sqlite"
    with closing(connect(path)) as connection:
        migrate(connection)

    outcomes = []
    with ExitStack() as stack:
        processes = []
        try:
            for owner in ("first", "second"):
                processes.append(stack.enter_context(subprocess.Popen(
                    [sys.executable, "-c", _WORKER, path, owner],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )))
            for process in processes:
                assert select([process.stdout], [], [], 5)[0]
                assert process.stdout.readline().strip() == "ready"
            for process in processes:
                process.stdin.write("acquire\n")
                process.stdin.flush()
            for process in processes:
                output, errors = process.communicate(timeout=5)
                assert process.returncode == 0, errors
                outcomes.append(output.strip())
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()

    assert outcomes.count("busy") == 1
    winner, token = next(outcome.split() for outcome in outcomes if outcome != "busy")
    assert token == "1"
    with closing(connect(path)) as connection:
        assert SqliteSimulatorLeases(connection).stop_allowed("host:14540", winner, 1)
