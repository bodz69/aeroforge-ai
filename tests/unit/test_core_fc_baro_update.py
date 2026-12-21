import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_baro_update() -> None:
    import math

    from aeroforge.core.fc.baro_update import baro_update
    from aeroforge.core.fc.memory import Memory

    s = Memory()
    baro_update(s, 0, None, 0.1)
    assert not s.initialized
    baro_update(s, 0, 8, 0.1)
    assert s.initialized and s.p == [0, 0, -8] and s.v == [0, 0, 0]
    baro_update(s, 2, None, 0.1)
    assert math.isclose(s.p[2], -7.99) and math.isclose(s.v[2], 0.2)
    baro_update(s, -2, 7, 0.1)
    assert math.isclose(s.p[2], -7.9016) and math.isclose(s.v[2], 0.0784)


if __name__ == "__main__":
    test_baro_update()
