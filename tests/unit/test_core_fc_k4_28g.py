import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_baro_weights():
    import math

    from aeroforge.core.fc.baro_update import baro_update
    from aeroforge.core.fc.memory import Memory

    for new, pos, vel in [({}, 0.08, 0.08), (dict(EST_BARO_POS_WEIGHT=0.5, EST_BARO_VEL_WEIGHT=0.2), 0.5, 0.2)]:
        s = Memory()
        s.params = {**s.params, **new}
        baro_update(s, 0., 8., 0.1)
        assert s.initialized and s.p == [0, 0, -8] and s.v == [0, 0, 0]
        baro_update(s, 0., 7., 0.1)
        assert math.isclose(s.p[2], -(8 - pos)) and math.isclose(s.v[2], vel)


if __name__ == "__main__":
    test_baro_weights()
