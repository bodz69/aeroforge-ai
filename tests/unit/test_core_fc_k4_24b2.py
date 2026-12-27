import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_action():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_action import action
    from aeroforge.core.fc.mode_table import TRANSITIONS

    pos = (1., -1., -4.)
    for mode, options in TRANSITIONS.items():
        for cmd in ["HOLD", "RTL", "LAND", "DISARMED", "MISSION", "SET_PARAM", "ARMED"]:
            for protection in ("fault", "latch", "clear"):
                g = Gate([], 8., {})
                g.flight.mode = mode
                g.flight.timer = 0.3
                if protection == "fault":
                    g.active.add("LINK")
                if protection == "latch":
                    g.action = "LAND"
                before = (g.flight.mode, g.action, g.anchor, g.started, g.flight.timer)
                result = action(g, cmd, 4., pos)
                after = (g.flight.mode, g.action, g.anchor, g.started, g.flight.timer)
                if protection != "clear":
                    assert result == "LINK_PROTECTED" and before == after
                elif cmd in options and cmd in ("HOLD", "RTL", "LAND"):
                    assert result == "accepted" and after == (cmd, cmd, pos, 4., 0.)
                else:
                    assert result == "LINK_MODE" and before == after


if __name__ == "__main__":
    test_action()
