import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_accept_field():
    from aeroforge.core.fc.flight_state import FlightState

    f = FlightState([(1., 2., -5.)], 5.)
    assert f.accept == 0.9
    assert (f.points, f.home, f.mode, f.index, f.timer, f.way) == ([(1., 2., -5.)], (0., 0., -5.), "DISARMED", 0, 0., [])
    f.arm()
    assert f.mode == "ARMED"
    f.mode = "LAND"
    assert f.touchdown(-0.1, 0., 0.3) is False and f.touchdown(-0.1, 0., 0.3) is True


if __name__ == "__main__":
    test_accept_field()
