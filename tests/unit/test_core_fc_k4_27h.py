import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_escalate_zones():
    from aeroforge.core.fc.escalate import escalate
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.params import default_params

    here = (100., 60., -9.)

    def flying(zones, action, kind="LINK"):
        g = Gate([(100., 0., -9.), (100., 100., -9.)], 9., default_params() | {f"FS_{kind}_ACTION": action})
        g.flight.mode, g.flight.index, g.flight.timer, g.zones = "MISSION", 1, 0.4, zones
        g.active.add(kind)
        return g

    g = flying([], "RTL")
    assert escalate(g, 12., here) == "ACTION_RTL"
    assert (g.action, g.flight.mode, g.anchor, g.started, g.flight.timer, g.flight.way) == ("RTL", "RTL", here, 12., 0., [])
    g = flying([(50., 30., 10.)], "RTL")
    assert escalate(g, 12., here) == "ACTION_RTL" and g.flight.mode == "RTL" and g.flight.way == [(100., 0., -9.)]
    g.flight.way = []
    assert escalate(g, 13., (100., 1., -9.)) == "ACTION_RTL" and g.flight.way == [] and g.started == 12., "a running action is not started again"
    g = flying([(50., 50., 60.)], "RTL")
    assert escalate(g, 12., here) == "ACTION_LAND"
    assert (g.action, g.flight.mode, g.anchor, g.started, g.flight.timer) == ("LAND", "LAND", here, 12., 0.)
    for action in ("HOLD", "LAND", "WARN"):
        g = flying([(50., 30., 10.)], action, "GPS")
        assert escalate(g, 12., here) == "ACTION_" + action and g.action == action and g.flight.way == []
        assert g.flight.mode == ("MISSION" if action == "WARN" else action)


if __name__ == "__main__":
    test_escalate_zones()
