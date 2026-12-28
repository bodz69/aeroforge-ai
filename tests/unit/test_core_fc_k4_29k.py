import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_apply_velocity():
    import math

    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_gate import Commands
    from aeroforge.core.params import default_params

    here = (30., 0., -9.)
    for more, north in [((), 30.), (((9., 0., 0.),), 36.75)]:
        g = Gate([(60., 0., -9.)], 9., default_params())
        c = Commands(g, {})
        assert c.apply({"command": "HOLD"}, 1., {}, here, *more) == "LINK_MODE", "not started"
        c.loaded = c.started = True
        g.flight.mode = "MISSION"
        assert c.apply({"command": "HOLD"}, 1., {}, here, *more) == "accepted"
        assert g.flight.mode == "HOLD" and math.dist(g.anchor, (north, 0., -9.)) < 1e-9


if __name__ == "__main__":
    test_apply_velocity()
