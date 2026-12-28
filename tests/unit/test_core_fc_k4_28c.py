import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_demand_params():
    import math

    from aeroforge.core.fc.demand import demand
    from aeroforge.core.fc.memory import Memory

    new = dict(NAV_CLIMB_MPS=2.5, NAV_DESCENT_MPS=0.7, POS_D_P=0.8, VEL_D_P=2., VEL_D_I=0.5, VEL_D_D=0.1)
    for changed in (False, True):
        s = Memory()
        if changed:
            s.params = {**s.params, **new}
        assert demand(s, 2, 20., 0., 0.1) == 0, "no demand before the altitude is known"
        s.initialized = True
        for i in (0, 1, 2):
            own = changed and i == 2
            up, down = ((2.5, 0.7) if own else (1.5, 1.)) if i == 2 else (3., 3.)
            pos, kp, ki, kd = (0.8, 2., 0.5, 0.1) if own else (0.55, 1.3, 0.25, 0.03)
            s.v[i] = 0.25
            for target in (20., -20., 0.6, -0.4):
                speed = max(-up, min(down, pos * target))
                integral = s.vi[i] + ki * (speed - 0.25) * 0.1
                got = demand(s, i, target, 2., 0.1)
                assert math.isclose(got, kp * (speed - 0.25) + integral - kd * 2, abs_tol=1e-12), (changed, i, target)
                assert math.isclose(s.vi[i], integral, abs_tol=1e-12)


if __name__ == "__main__":
    test_demand_params()
