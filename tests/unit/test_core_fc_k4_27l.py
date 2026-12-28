import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_reroute():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.mode_table import TRANSITIONS
    from aeroforge.core.fc.reroute import reroute

    old = [(100., 0., -9.), (100., 100., -9.)]
    for mode in TRANSITIONS:
        for hold in (True, False):
            for action in ("NONE", "WARN", "HOLD", "RTL", "LAND"):
                g = Gate(old, 9., {})
                g.flight.mode, g.flight.index, g.flight.way, g.hold, g.action = mode, 1, [(3., 3., -9.)], hold, action
                got = reroute(g, [(80., -20.), (60., 5.)])
                state = (g.flight.points, g.flight.index, g.flight.way, g.flight.mode, g.hold, g.action)
                if action in ("NONE", "WARN") and hold and mode == "HOLD":
                    assert got == "accepted"
                    assert state == ([(80., -20., -9.), (60., 5., -9.)], 0, [], "MISSION", False, action)
                else:
                    assert got == ("LINK_PROTECTED" if action in ("HOLD", "RTL", "LAND") else "LINK_MODE")
                    assert state == (old, 1, [(3., 3., -9.)], mode, hold, action)
    assert old == [(100., 0., -9.), (100., 100., -9.)]


if __name__ == "__main__":
    test_reroute()
