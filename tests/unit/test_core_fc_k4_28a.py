import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_memory_params():
    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.params import default_params

    a, b = Memory(), Memory()
    assert a.params == default_params() and a.params["RATE_ROLL_P"] == 12
    a.params["RATE_ROLL_P"] = 5
    assert b.params["RATE_ROLL_P"] == 12 and default_params()["RATE_ROLL_P"] == 12, "every vehicle has its own set"
    assert (a.q, a.previous, a.p, a.v, a.vi, a.ri) == ((1., 0., 0., 0.), (0., 0., 0.), [0.] * 3, [0.] * 3, [0.] * 3, [0.] * 3)
    assert (a.initialized, a.cruise_mps, a.leg_start, a.leg_end, a.drag) == (False, None, (0., 0.), (0., 0.), [0., 0.])


if __name__ == "__main__":
    test_memory_params()
