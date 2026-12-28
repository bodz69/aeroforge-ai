import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_controller_params():
    import json

    from aeroforge.core.fc.controller import Controller
    from aeroforge.core.params import default_params

    root = Path(__file__).resolve().parents[2]
    vehicle = json.loads((root / "contracts/core/vehicles/quad_x_2kg.json").read_text())
    assert Controller(vehicle).state.params == default_params()
    mine = {**default_params(), "RATE_ROLL_P": 20.}
    c = Controller(vehicle, mine)
    assert c.state.params == mine and c.vehicle is vehicle
    mine["RATE_ROLL_P"] = 1.
    assert c.state.params["RATE_ROLL_P"] == 20., "a copy, later changes outside have no effect"
    assert Controller(vehicle, params=default_params()).moments == c.moments


if __name__ == "__main__":
    test_controller_params()
