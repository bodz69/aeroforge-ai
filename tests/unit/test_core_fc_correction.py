"""Accelerometer tilt correction."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_correction() -> None:
    from aeroforge.core.fc.correction import corrected_rate
    from aeroforge.core.sim6.model import rotate

    gyro = (0, 1, 2)
    level = (1, 0, 0, 0)
    assert corrected_rate(level, gyro, (0, 0, 0), 1) == gyro
    for scale in (1.0, 1e-13):
        got = corrected_rate(level, gyro, (0, -3 * scale, -4 * scale), 2)
        assert math.dist(got, (1.2, 1, 2)) < 1e-12
    tilted = (0.8, 0.6, 0, 0)
    force = rotate(tilted, (0, 0, -9.81), inverse=True)
    assert math.dist(corrected_rate(tilted, gyro, force, 2), gyro) < 1e-12
    assert math.dist(corrected_rate(tilted, gyro, (-1, 0, 0), 1), (0, 0.72, 2.96)) < 1e-12
    assert math.dist(corrected_rate((0.8, 0, 0.6, 0), gyro, (0, 0, -1), 1), (0, 0.04, 2)) < 1e-12


if __name__ == "__main__":
    test_correction()
    print("WO8a acceptance: PASS")
