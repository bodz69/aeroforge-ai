import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_leg_memory():
    from aeroforge.core.fc.memory import Memory

    a, b = Memory(), Memory()
    assert a.cruise_mps is None
    a.cruise_mps, a.leg_start, a.leg_end = 10., (3., 4.), (-9., 7.)
    assert b.cruise_mps is None and b.leg_start == b.leg_end == (0., 0.)


if __name__ == "__main__":
    test_leg_memory()
