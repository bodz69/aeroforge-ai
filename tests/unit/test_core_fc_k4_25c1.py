import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_switch():
    from aeroforge.core.fc.leg_switch import switch
    from aeroforge.core.fc.memory import Memory

    s = Memory()
    home, a, b = (0., 0.), (150., 40.), (100., -60.)

    def go(n, e, end):
        s.p[:] = [n, e, -8.]
        others = {k: v for k, v in vars(s).items() if k not in ("leg_start", "leg_end")}
        assert switch(s, end) is None
        assert {k: v for k, v in vars(s).items() if k not in ("leg_start", "leg_end")} == others
        return s.leg_start, s.leg_end

    assert go(0.1, 0., home) == (home, home)
    # A new leg starts exactly at the planned corner once the vehicle is near it.
    assert go(0.5, -0.3, a) == (home, a)
    assert go(70., 20., a) == (home, a)
    assert go(149.4, 40.3, b) == (a, b)
    # A target that changes on the way starts the leg at the vehicle.
    assert go(120., -20., home) == ((120., -20.), home)
    assert go(60., -10., home) == ((120., -20.), home)
    assert go(2., 0., a) == (home, a)
    assert go(2.1, 0., b) == ((2.1, 0.), b)


if __name__ == "__main__":
    test_switch()
