import csv

from aeroforge.core.fc.memory import Memory
from aeroforge.core_runner.flight import Health
from aeroforge.core_runner_v3.vehicle_log import tables, telemetry


def test_vehicle_tables_ignore_truth_and_fault_labels():
    state = Memory()
    state.p[:] = [1, 2, -7]
    health = Health(100, 82, True, 12, (1.0, 32.0))
    sample = telemetry(state, health, "MISSION", 0.3, 22, 17)
    rows = [dict(sample, sim_s=t, truth=[0, 0, 0], event="FS_NAV") for t in range(481)]
    rows[15]["sats"] = 0
    commands = [(0.1, dict(command="ARM"))]
    before = tables(rows, commands)
    for row in rows:
        row.update(truth=[50, 70, 9], event="ACTION_HOLD")
    assert tables(rows, commands) == before
    data = list(csv.DictReader(before["vehicle_log.csv"].decode().splitlines()))
    assert len(data) == 240 and data[7]["sats"] == "0"
    assert float(data[0]["gps_error_m"]) == 30
    assert b"FS_" not in before["vehicle_log.csv"]
