import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_escalate() -> None:
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.escalate import escalate
    from aeroforge.core.params import default_params

    g = Gate([], 8.0, default_params())
    g.flight.mode = "MISSION"
    p = (2.0, 4.0, -8.0)
    g.active = {"GPS", "LINK"}
    assert escalate(g, 4, p) == "ACTION_RTL"
    assert (g.anchor, g.started, g.action, g.flight.mode) == (p, 4, "RTL", "RTL")
    g.active = {"GPS"}
    assert escalate(g, 5, (0.0, 0.0, 0.0)) == "ACTION_RTL"
    assert g.anchor == p and g.started == 4
    g.active.add("NAV")
    assert escalate(g, 6, p) == "ACTION_LAND"
    assert g.flight.mode == "LAND" and g.started == 6


if __name__ == "__main__":
    test_escalate()
