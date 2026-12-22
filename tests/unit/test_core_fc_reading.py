import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from dataclasses import FrozenInstanceError

from aeroforge.core.fc.reading import Reading


def test_reading() -> None:
    imu = Reading(1.0, "gyro", (2.0,))
    assert (imu.t, imu.kind, imu.values, imu.sats, imu.fix) == (1.0, "gyro", (2.0,), None, None)
    gps = Reading(2.0, "gps", (), 5, False)
    assert gps.sats == 5 and gps.fix is False
    try:
        setattr(imu, "kind", "other")
    except FrozenInstanceError:
        return
    raise AssertionError("mutable")


if __name__ == "__main__":
    test_reading()
