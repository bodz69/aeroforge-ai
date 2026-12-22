import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_respond() -> None:
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.respond import respond
    from aeroforge.core.params import default_params

    p = default_params() | dict(
        FS_GPS_DELAY_S=0, FS_LINK_DELAY_S=0, FS_BAT_DELAY_S=0, FS_BAT_ACTION="WARN"
    )
    g = Gate([(20.0, 0.0, -8.0)], 8.0, p)
    g.flight.mode = "MISSION"
    x = (10.0, 2.0, -8.0)
    y = (11.0, 3.0, -7.0)
    assert respond(g, 1, x, {"GPS": True}) == ["FS_GPS", "ACTION_HOLD"]
    assert (g.flight.mode, g.action, g.started, g.anchor) == ("HOLD", "HOLD", 1, x)
    assert respond(g, 2, y, {"GPS": True, "BAT": True}) == ["FS_BAT", "ACTION_HOLD"]
    assert (g.started, g.anchor) == (1, x)
    assert respond(g, 3, y, {"GPS": False}) == ["CLEAR_GPS"]
    assert g.action == "HOLD" and g.flight.mode == "HOLD"
    assert respond(g, 4, y, {"LINK": True, "NAV": True}) == [
        "FS_LINK",
        "FS_NAV",
        "ACTION_LAND",
    ]
    assert (g.flight.mode, g.action, g.started, g.anchor) == ("LAND", "LAND", 4, y)
    assert respond(g, 5, x, {"NAV": True}) == [] and g.anchor == y
    for advisory in ("NONE", "WARN"):
        h = Gate([], 8.0, p | {"FS_NAV_ACTION": advisory})
        h.flight.mode = "TAKEOFF"
        assert respond(h, 1, x, {"NAV": True}) == ["FS_NAV", "ACTION_" + advisory]
        assert h.flight.mode == "TAKEOFF"


if __name__ == "__main__":
    test_respond()
