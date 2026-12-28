import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_hold_time():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.guidance import guidance
    from aeroforge.core.params import default_params

    still, here = (0., 0., 0.), (5., 1., -8.)
    for params, length in [(default_params(), 6.), ({**default_params(), "FS_HOLD_S": 2.}, 2.), ({}, 6.)]:
        g = Gate([(20., 0., -8.)], 8., params)
        g.flight.mode, g.action, g.anchor, g.started = "HOLD", "HOLD", (5., 0., -8.), 10.
        assert guidance(g, 10. + length - 0.01, here, still, 0.01) == (5., 0., -8.) and g.flight.mode == "HOLD"
        assert guidance(g, 10. + length, here, still, 0.01) == (5., 0., 1.) and g.flight.mode == "LAND"


if __name__ == "__main__":
    test_hold_time()
