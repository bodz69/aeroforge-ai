import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_accel_gate():
    import math

    from aeroforge.core.fc.complementary import complementary
    from aeroforge.core.fc.inertial import inertial
    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.fc.rotation import rotate

    g = 9.80665
    for new, weight, gate in [({}, 0.04, 0.3), (dict(EST_ACCEL_WEIGHT=0.5, EST_ACCEL_GATE_MPS2=1.0), 0.5, 1.0)]:
        s = Memory()
        s.params = {**s.params, **new}
        q = s.q
        for size in (g, g + gate * 0.9, g + gate * 1.1, g - gate * 0.9, g - gate * 1.1, g + 5, 4.):
            accel, gyro = (0.48 * size, 0.6 * size, -0.64 * size), (0.2, -0.1, 0.3)
            q = complementary(q, gyro, accel, 0.05, weight if abs(size - g) < gate else 0.)
            got = inertial(s, gyro, accel, 0.05)
            assert math.dist(s.q, q) < 1e-12, (size, gate)
            north, east, down = rotate(q, accel)
            assert math.dist(got, (north, east, g + down)) < 1e-12


if __name__ == "__main__":
    test_accel_gate()
