import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_action():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_action import action
    from aeroforge.core.fc.link_permit import permit
    from aeroforge.core.fc.mode_table import TRANSITIONS

    pos = (1., -1., -4.)
    accepted = 0
    for mode in TRANSITIONS:
        for cmd in ["HOLD", "RTL", "LAND", "DISARMED", "MISSION", "SET_PARAM", "ARMED"]:
            for latched in ("NONE", "WARN", "HOLD", "RTL", "LAND"):
                for held in (False, True):
                    g = Gate([], 8., {})
                    g.flight.mode, g.flight.timer, g.action, g.hold = mode, 0.3, latched, held
                    before = (g.flight.mode, g.action, g.hold, g.anchor, g.started, g.flight.timer)
                    expected = permit(g, cmd)
                    assert action(g, cmd, 4., pos) == expected, (mode, cmd, latched)
                    after = (g.flight.mode, g.action, g.hold, g.anchor, g.started, g.flight.timer)
                    if expected == "accepted":
                        accepted += 1
                        assert after == (cmd, "LAND" if cmd == "LAND" else latched, cmd == "HOLD", pos, 4., 0.), (mode, cmd, latched)
                    else:
                        assert after == before, (mode, cmd, latched)
    assert accepted == 2 * (2 * (3 + 4) + 5 * 5)


if __name__ == "__main__":
    test_action()
