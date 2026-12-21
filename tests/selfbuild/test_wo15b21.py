import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_gps_update() -> None:
    import math

    from aeroforge.core.fc.gps_update import gps_update
    from aeroforge.core.fc.memory import Memory

    s = Memory()
    s.p[2], s.v[2] = -3, 8
    gps_update(s, (0, 0, 0), (4, -8, 0, -1, 2, 0), 0.01)
    assert s.p == [0.2, -0.4, -3] and s.v == [-0.8, 1.6, 8]
    gps_update(s, (1, -3, 2), None, 0.2)
    assert math.dist(s.p, (0.06, -0.14, -3)) < 1e-12
    assert math.dist(s.v, (-0.6, 1, 8)) < 1e-12


if __name__ == "__main__":
    test_gps_update()
