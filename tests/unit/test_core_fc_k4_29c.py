import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_estimate_tilt():
    import math

    from aeroforge.core.fc.estimate import estimate
    from aeroforge.core.fc.gps_axis import gps_axis
    from aeroforge.core.fc.inertial import inertial
    from aeroforge.core.fc.level import level
    from aeroforge.core.fc.memory import Memory

    for gain, ready in [(None, True), (0.3, True), (0.3, False)]:
        s, t = Memory(), Memory()
        for m in (s, t):
            m.initialized = ready
            m.p[:], m.v[:] = [3., -4., -10.], [2., 1., 0.]
            if gain is not None:
                m.params = {**m.params, "EST_GPS_TILT_WEIGHT": gain}
        for gps in (None, (3.5, -4., -10., 2.05, 1.02, 0.), None, (3., -4.5, -10., 5., -3., 0.), (3., -4., -10., 2.1, 0.9, 0.)):
            gyro, accel, dt = (0.01, -0.02, 0.03), (0.5, -0.3, -9.7), 0.05
            a = inertial(t, gyro, accel, dt)
            if gps and ready:
                r = [gps[3] - t.v[0] - a[0] * dt, gps[4] - t.v[1] - a[1] * dt]
                k = min(1., 0.2 / max(1e-9, math.hypot(*r)))
                t.q = level(t.q, (r[0] * k, r[1] * k), 0.1 if gain is None else gain)
            for i in (0, 1):
                gps_axis(t, i, a[i], gps, dt)
            assert estimate(s, gyro, accel, gps, None, dt) == a
            assert math.dist(s.q, t.q) < 1e-12 and math.dist(s.p[:2], t.p[:2]) < 1e-12 and math.dist(s.v[:2], t.v[:2]) < 1e-12, (gain, ready, gps)


if __name__ == "__main__":
    test_estimate_tilt()
