import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_accel_weight():
    import math

    from aeroforge.core.fc.complementary import complementary
    from aeroforge.core.fc.inertial import inertial
    from aeroforge.core.fc.memory import Memory

    for new, gain in [({}, 0.04), (dict(EST_ACCEL_WEIGHT=0.5), 0.5)]:
        s = Memory()
        s.params = {**s.params, **new}
        q = s.q
        for gyro, accel in [((0.2, -0.1, 0.3), (1., 2., -9.55)), ((0., 0.3, 0.), (-1., 0.5, -9.74))]:
            q = complementary(q, gyro, accel, 0.05, gain)
            inertial(s, gyro, accel, 0.05)
            assert math.dist(s.q, q) < 1e-12


if __name__ == "__main__":
    test_accel_weight()
