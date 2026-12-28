import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_steer_params():
    import math

    from aeroforge.core.fc.drag import measured_drag
    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.fc.steer import steer
    from aeroforge.core.fc.track import track

    new = dict(POS_ALONG_P=0.4, POS_SIDE_P=1.3, NAV_DRAG_FILTER_S=0.5, VEL_H_P=3., NAV_ACCEL_MPS2=4.)
    acc = (0.3, -1.5, 0.2)
    for changed in (False, True):
        ka, ks, tau, kv, top = (0.4, 1.3, 0.5, 3., 4.) if changed else (0.55, 0.95, 0.2, 2., 8.)
        s = Memory()
        if changed:
            s.params = {**s.params, **new}
        s.cruise_mps, s.initialized = 6., True
        s.q = (math.cos(0.1), 0.6 * math.sin(0.1), -0.8 * math.sin(0.1), 0.)
        s.v[:] = [0.2, -0.6, 1.]
        s.drag[:] = drag = [0.5, -1.]
        now = measured_drag(s.q, acc)
        end = (150., 40.)
        for p in [(1., -1.), (60., 18.), (60., 12.), (148., 39.), (151., 40.5)]:
            s.p[:2] = p
            want = track((0., 0.), end, p, 6., (ka, ks))
            drag = [d + (x - d) * 0.05 / tau for d, x in zip(drag, now)]
            free = [kv * (w - v) - d for w, v, d in zip(want, (0.2, -0.6), drag)]
            scale = min(1., top / max(math.hypot(*free), 1e-9))
            got = steer(s, end, acc, 0.05)
            assert math.dist(got, (scale * free[0], scale * free[1])) < 1e-10 and math.dist(s.drag, drag) < 1e-10


if __name__ == "__main__":
    test_steer_params()
