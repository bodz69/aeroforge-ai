import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_admitted_outer():
    import math

    from aeroforge.core.fc.demand import demand
    from aeroforge.core.fc.hover import hover_force
    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.fc.outer import outer
    from aeroforge.core.fc.steer import steer
    from aeroforge.core.fc.thrust import thrust_setpoint
    from aeroforge.core.vehicle import GRAVITY

    for speed in (None, 1., 10.):
        a, b = Memory(), Memory()
        for s in (a, b):
            s.cruise_mps, s.initialized = speed, True
            s.p[:] = [0.7, -0.4, -3.]
        acc = (0.8, -0.3, 0.7)
        for end in [(150., 40.), (100., -60.), (-60., -20.), (-20., 80.), (0., 0.)]:
            if speed is None:
                xy = tuple(demand(a, i, end[i], acc[i], 0.01) for i in range(2))
            else:
                xy = steer(a, end, acc, 0.01)
            z = demand(a, 2, -8., acc[2], 0.01)
            q, t = thrust_setpoint(hover_force((*xy, z), 2., GRAVITY))
            got, thrust = outer(b, (*end, -8.), acc, 2., 0.01)
            assert math.dist((*got, thrust, *b.vi), (*q, t, *a.vi)) < 1e-10
            assert (a.leg_start, a.leg_end, a.drag) == (b.leg_start, b.leg_end, b.drag)


if __name__ == "__main__":
    test_admitted_outer()
