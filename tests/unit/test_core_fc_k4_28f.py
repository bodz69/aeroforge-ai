import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_gps_weights():
    import math

    from aeroforge.core.fc.gps_axis import gps_axis
    from aeroforge.core.fc.memory import Memory

    gps = (4., -8., 0., -1., 2., 0.)
    for new, pos, vel in [({}, 0.02, 0.8), (dict(EST_GPS_POS_WEIGHT=0.5, EST_GPS_VEL_WEIGHT=0.1), 0.5, 0.1)]:
        s = Memory()
        s.params = {**s.params, **new}
        gps_axis(s, 1, 0., gps, 0.01)
        gps_axis(s, 0, 0., gps, 0.01)
        assert math.dist(s.p, (4 * pos, -8 * pos, 0)) < 1e-12 and math.dist(s.v, (-vel, 2 * vel, 0)) < 1e-12
        gps_axis(s, 0, 1., None, 0.2)
        assert math.isclose(s.p[0], 4 * pos - 0.2 * vel + 0.02) and math.isclose(s.v[0], 0.2 - vel)


if __name__ == "__main__":
    test_gps_weights()
