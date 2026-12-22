import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_guidance() -> None:
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.guidance import guidance
    from aeroforge.core.params import default_params

    p = (12.0, 5.0, -8.0)
    v = (0.0, 0.0, 0.0)
    for a in ("LAND", "HOLD", "RTL"):
        g = Gate([(20.0, 0.0, -8.0)], 8.0, default_params())
        g.action = g.flight.mode = a
        g.anchor = p
        g.started = 3.0
        if a == "HOLD":
            assert (
                guidance(g, 8.99, (11.0, 4.0, -7.0), v, 0.1) == p
                and g.flight.mode == "HOLD"
            )
        if a == "RTL":
            assert guidance(g, 4, p, v, 0.1) == g.flight.home and g.flight.mode == "RTL"
            assert (
                guidance(g, 5, g.flight.home, v, 0.1) == (0, 0, 1)
                and g.flight.mode == "LAND"
            )
        else:
            assert guidance(g, 9, p, v, 0.1) == (12, 5, 1) and g.flight.mode == "LAND"
        for i in range(5):
            guidance(g, 10 + i / 8, v, v, 0.125)
        assert g.flight.mode == "DISARMED"
    g = Gate([(20.0, 0.0, -8.0)], 8.0, default_params())
    g.flight.mode = "MISSION"
    assert guidance(g, 5, p, v, 0.1) == (20.0, 0.0, -8.0)


if __name__ == "__main__":
    test_guidance()
