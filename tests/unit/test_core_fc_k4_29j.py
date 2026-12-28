import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_action_stop():
    import math

    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_action import action
    from aeroforge.core.params import default_params

    here = (30., 0., -9.)
    for command in ("HOLD", "RTL", "LAND"):
        for more, params, place in [((), {}, None), (((0., 3., 0.),), {}, None), (((0., 9., 0.),), {}, 6.75), (((0., 9., 0.),), {"NAV_BRAKE_MPS2": 3.}, 13.5)]:
            g = Gate([(60., 0., -9.)], 9., {**default_params(), **params})
            g.flight.mode, g.flight.timer = "MISSION", 0.4
            assert action(g, command, 5., here, *more) == "accepted"
            assert (g.flight.mode, g.started, g.flight.timer, g.hold) == (command, 5., 0., command == "HOLD")
            assert g.action == ("LAND" if command == "LAND" else "NONE")
            assert math.dist(g.anchor, (30., place or 0., -9.)) < 1e-9, (command, more, g.anchor)
            assert g.flight.way == ([(30., place, -9.)] if command == "RTL" and place else [])
    g = Gate([(60., 0., -9.)], 9., {})
    g.flight.mode, g.action = "MISSION", "RTL"
    assert action(g, "HOLD", 5., here, (0., 9., 0.)) == "LINK_PROTECTED" and g.anchor == (0., 0., 0.)
    g.action = "NONE"
    assert action(g, "HOLD", 5., here, (0., 9., 0.)) == "accepted" and math.dist(g.anchor, (30., 6.75, -9.)) < 1e-9


if __name__ == "__main__":
    test_action_stop()
