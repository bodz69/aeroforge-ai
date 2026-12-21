import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_measurements() -> None:
    from aeroforge.core.fc.measurements import measurements
    from aeroforge.core.sim6.sensors import Reading

    g, a, fix = (1, 2, 3), (0, 0, -9), (1, -2, 3, -4, 5, 6)
    imu = [Reading(0, "accel", a), Reading(0, "gyro", g)]
    assert measurements(imu) == (g, a, None, None)
    assert measurements(
        imu + [Reading(0, "gps", fix, fix=False), Reading(0, "baro", (8,))]
    ) == (g, a, None, 8)
    assert measurements(
        [Reading(0, "gps", fix, fix=True), Reading(0, "baro", (0,))] + imu
    ) == (g, a, fix, 0)


if __name__ == "__main__":
    test_measurements()
