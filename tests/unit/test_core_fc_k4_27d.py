import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_way_field():
    from aeroforge.core.fc.flight_state import FlightState

    a, b = FlightState([(1., 2., -5.)], 5.), FlightState([], 8.)
    assert a.way == [] and b.way == []
    a.way.append((1., 1., -5.))
    assert b.way == []
    assert (a.points, a.home, a.mode, a.index, a.timer) == ([(1., 2., -5.)], (0., 0., -5.), "DISARMED", 0, 0.)
    a.arm()
    assert a.mode == "ARMED"
    a.mode = "LAND"
    assert a.touchdown(-0.1, 0., 0.3) is False and a.touchdown(-0.1, 0., 0.3) is True
    assert a.touchdown(-3., 0., 0.3) is False and a.timer == 0


if __name__ == "__main__":
    test_way_field()
