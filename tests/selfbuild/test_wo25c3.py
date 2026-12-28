import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_steering():
    import math

    from aeroforge.core.fc.drag import measured_drag
    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.fc.steer import steer
    from aeroforge.core.fc.track import track

    for speed in (1., 10.):
        s = Memory()
        s.cruise_mps = speed
        s.q = (math.cos(0.1), 0.6 * math.sin(0.1), -0.8 * math.sin(0.1), 0.)
        s.p[:] = [2., -3., -8.]
        s.v[:] = [0.2, -0.6, 1.]
        s.vi[:] = [1.19, -0.9, 0.7]
        s.drag[:] = drag = [0.5, -1.]
        acc = (0.3, -1.5, 0.2)
        now = measured_drag(s.q, acc)
        home, a, b = (0., 0.), (150., 40.), (100., -60.)
        # Position, start of the leg and target: normal corners, then a return home from the middle of a leg.
        for p, start, end in [((2., -3.), home, home), ((1., -1.), home, a), ((60., 18.), home, a), ((149.5, 41.), a, b),
                              ((130., 1.), a, b), ((120., -21.), (120., -21.), home), ((50., -8.), (120., -21.), home)]:
            s.p[:2] = p
            want = track(start, end, p, speed) if s.initialized else (0., 0.)
            drag = [d + (x - d) * 0.1 / 0.5 for d, x in zip(drag, now)]
            free = [1.6 * (w - v) - d for w, v, d in zip(want, (0.2, -0.6), drag)]
            scale = min(1., 8. / max(math.hypot(*free), 1e-9))
            got = steer(s, end, acc, 0.1)
            assert math.dist(got, (scale * free[0], scale * free[1])) < 1e-10
            assert math.dist(s.drag, drag) < 1e-10
            assert s.vi == [1.19, -0.9, 0.7]
            assert (s.leg_start, s.leg_end) == (start, end)
            s.initialized = True


if __name__ == "__main__":
    test_steering()
