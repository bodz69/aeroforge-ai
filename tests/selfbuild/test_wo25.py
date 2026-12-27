import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_cruise():
    from aeroforge.core.fc.demand import demand
    from aeroforge.core.fc.memory import Memory

    assert Memory().cruise_mps == 3
    for speed in (1., 3., 6.5, 10.):
        for axis in range(3):
            for target in (-100., 1., 100.):
                s = Memory()
                s.cruise_mps = speed
                s.initialized = True
                low, high = (-speed, speed) if axis < 2 else (-1.5, 1.)
                v = max(low, min(high, target * 0.55))
                assert math.isclose(demand(s, axis, target, 0., 0.01), v * 1.3025)
                assert math.isclose(s.vi[axis], v * 0.0025)


if __name__ == "__main__":
    test_cruise()
