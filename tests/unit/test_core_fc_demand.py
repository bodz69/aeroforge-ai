import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_demand() -> None:
    import math

    from aeroforge.core.fc.demand import demand
    from aeroforge.core.fc.memory import Memory

    s = Memory()
    assert demand(s, 0, 20, 0, 0.1) == 0
    s.v[1] = 0.4
    assert math.isclose(demand(s, 1, 20, 2, 0.1), -0.59)
    assert math.isclose(s.vi[1], -0.01)
    s = Memory()
    s.initialized = True
    for axis, target, speed in [
        (0, 20, 3),
        (1, -20, -3),
        (2, 20, 1),
        (2, -20, -1.5),
        (0, 1, 0.55),
    ]:
        s.v[axis] = 0.25
        integral = s.vi[axis] + 0.025 * (speed - 0.25)
        result = demand(s, axis, target, 2, 0.1)
        assert math.isclose(result, 1.3 * (speed - 0.25) + integral - 0.06)
        assert math.isclose(s.vi[axis], integral)


if __name__ == "__main__":
    test_demand()
