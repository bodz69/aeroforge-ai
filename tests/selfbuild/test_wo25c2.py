import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_steering():
    import math

    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.fc.steer import steer
    from aeroforge.core.fc.track import track
    from aeroforge.core.fc.velocity import velocity_pid

    for speed in (1., 10.):
        s = Memory()
        s.cruise_mps = speed
        s.p[:] = [2., -3., -8.]
        s.v[:] = [0.2, -0.6, 1.]
        s.vi[:] = [1.19, -0.9, 0.7]
        acc = (0.3, -1.5)
        home, a, b = (0., 0.), (150., 40.), (100., -60.)
        # Position, start of the leg and target: normal corners, then a return home from the middle of a leg.
        for p, start, end in [((2., -3.), home, home), ((1., -1.), home, a), ((60., 18.), home, a), ((149.5, 41.), a, b),
                              ((130., 1.), a, b), ((120., -21.), (120., -21.), home), ((50., -8.), (120., -21.), home)]:
            s.p[:2] = p
            vel = track(start, end, p, speed) if s.initialized else (0., 0.)
            results = [velocity_pid(vel[i], s.v[i], acc[i], s.vi[i], 0.1, 1.3, 0.25, 0.03, 1.2) for i in (0, 1)]
            got = steer(s, end, acc, 0.1)
            assert math.dist(got, [r[0] for r in results]) < 1e-10
            assert math.dist(s.vi, [results[0][1], results[1][1], 0.7]) < 1e-10
            assert (s.leg_start, s.leg_end) == (start, end)
            s.initialized = True


if __name__ == "__main__":
    test_steering()
