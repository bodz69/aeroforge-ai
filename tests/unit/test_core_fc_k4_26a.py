import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_permit():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_permit import permit
    from aeroforge.core.fc.mode_table import TRANSITIONS

    airborne = {"TAKEOFF", "MISSION", "NAV"}
    allowed = {"HOLD": airborne, "RTL": airborne | {"HOLD"}, "LAND": airborne | {"HOLD", "RTL"}}
    for mode in TRANSITIONS:
        for cmd in ["HOLD", "RTL", "LAND", "DISARMED", "MISSION", "SET_PARAM", "ARMED", "NONE", "WARN", ""]:
            for latched in ("NONE", "WARN", "HOLD", "RTL", "LAND"):
                for active in (set(), {"LINK"}):
                    g = Gate([], 8., {})
                    g.flight.mode, g.action = mode, latched
                    g.active |= active
                    before = (g.flight.mode, g.action, g.active.copy(), g.anchor, g.started, g.flight.timer)
                    if latched in ("HOLD", "RTL", "LAND") and cmd != "LAND":
                        expected = "LINK_PROTECTED"
                    else:
                        expected = "accepted" if mode in allowed.get(cmd, ()) else "LINK_MODE"
                    result = permit(g, cmd)
                    assert result == expected, (mode, cmd, latched, active)
                    assert before == (g.flight.mode, g.action, g.active, g.anchor, g.started, g.flight.timer)


if __name__ == "__main__":
    test_permit()
