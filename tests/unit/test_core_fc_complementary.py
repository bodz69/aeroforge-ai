"""Gyro and accelerometer complementary attitude filter."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_complementary() -> None:
    from aeroforge.core.fc.complementary import complementary
    from aeroforge.core.sim6.model import rotate
    from aeroforge.core.vehicle import GRAVITY

    level = (1, 0, 0, 0)
    zero = (0, 0, 0)
    rest = (0, 0, -GRAVITY)
    for accel in (rest, zero):
        q = complementary(level, (0, 0, 2), accel, 0.1, 1)
        assert math.dist(q, (1 / math.sqrt(1.01), 0, 0, 0.1 / math.sqrt(1.01))) < 1e-12
    start = (0.8, 0.6, 0, 0)
    q = complementary(start, (0, 2, 0), zero, 0.1, 2)
    assert math.dist(q, [a / math.sqrt(1.01) for a in (0.8, 0.6, 0.08, 0.06)]) < 1e-12
    for target in (start, (0.8, 0, -0.6, 0), (0.8, 0.36, 0.48, 0)):
        force = rotate(target, rest, inverse=True)
        q = level
        for _ in range(2000):
            q = complementary(q, zero, force, 0.0025, 3)
            assert math.isclose(math.hypot(*q), 1, rel_tol=1e-12)
        assert math.dist(q, target) < 1e-6, q
    q = complementary(level, zero, (0, -3, -4), 0.1, 2)
    assert math.isclose(q[1] / q[0], 0.06, rel_tol=1e-10)


if __name__ == "__main__":
    test_complementary()
    print("WO8 acceptance: PASS")
