import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_gps_axis():
    import math

    from aeroforge.core.fc.gps_axis import gps_axis
    from aeroforge.core.fc.memory import Memory

    s = Memory()
    gps = (4, -8, 0, -1, 2, 0)
    gps_axis(s, 1, 0, gps, 0.01)
    assert math.dist(s.p, (0, -0.16, 0)) < 1e-12 and math.dist(s.v, (0, 1.6, 0)) < 1e-12
    gps_axis(s, 0, 0, gps, 0.01)
    assert math.dist(s.p, (0.08, -0.16, 0)) < 1e-12 and math.dist(s.v, (-0.8, 1.6, 0)) < 1e-12
    gps_axis(s, 0, 1, None, 0.2)
    assert math.dist(s.p, (-0.06, -0.16, 0)) < 1e-12
    assert math.dist(s.v, (-0.6, 1.6, 0)) < 1e-12


if __name__ == "__main__":
    test_gps_axis()
