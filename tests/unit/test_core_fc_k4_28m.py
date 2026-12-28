import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_gate_radius():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.params import default_params

    p = default_params()
    g = Gate([(20., 0., -8.)], 8., p)
    assert g.flight.accept == 0.9 and g.params is p
    assert Gate([], 8., {**p, "NAV_ACCEPT_RADIUS_M": 2.5}).flight.accept == 2.5
    assert Gate([], 8., {}).flight.accept == 0.9
    assert (g.since, g.active, g.action, g.anchor, g.started, g.hold, g.zones) == ({}, set(), "NONE", (0., 0., 0.), 0., False, [])


if __name__ == "__main__":
    test_gate_radius()
