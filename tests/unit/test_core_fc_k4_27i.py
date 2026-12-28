import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_action_zones():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_action import action

    here = (100., 60., -9.)

    def flying(zones, mode="MISSION", latched="NONE"):
        g = Gate([(100., 0., -9.), (100., 100., -9.)], 9., {})
        g.flight.mode, g.flight.index, g.flight.timer, g.zones, g.action = mode, 1, 0.4, zones, latched
        return g

    for zones, way in (([], []), ([(50., 30., 10.)], [(100., 0., -9.)])):
        for mode in ("MISSION", "HOLD"):
            g = flying(zones, mode)
            g.hold = mode == "HOLD"
            assert action(g, "RTL", 5., here) == "accepted"
            assert (g.flight.mode, g.action, g.hold, g.anchor, g.started, g.flight.timer, g.flight.way) == ("RTL", "NONE", False, here, 5., 0., way)
    g = flying([(50., 50., 60.)])
    assert action(g, "RTL", 5., here) == "accepted"
    assert (g.flight.mode, g.action, g.hold, g.anchor) == ("LAND", "LAND", False, here)
    g = flying([(50., 30., 10.)])
    assert action(g, "HOLD", 5., here) == "accepted" and g.hold is True and g.flight.way == [] and g.flight.mode == "HOLD"
    g = flying([(50., 30., 10.)], latched="RTL")
    assert action(g, "RTL", 5., here) == "LINK_PROTECTED" and g.flight.way == [] and g.anchor == (0., 0., 0.)


if __name__ == "__main__":
    test_action_zones()
