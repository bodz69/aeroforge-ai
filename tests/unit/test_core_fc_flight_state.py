import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_flight_state() -> None:
    from unittest.mock import patch

    from aeroforge.core.fc.flight_state import FlightState

    route = [(20, 0, -6)]
    f = FlightState(route, 6)
    assert f.points == route and f.home == (0, 0, -6)
    assert (f.mode, f.index, f.timer) == ("DISARMED", 0, 0)
    with patch.dict("aeroforge.core.fc.mode_table.TRANSITIONS", {"DISARMED": ()}):
        try:
            f.arm()
        except ValueError:
            assert f.mode == "DISARMED"
        else:
            raise AssertionError("denied arming")
    f.arm()
    assert f.mode == "ARMED" and not f.touchdown(0, 0, 1)
    f.mode = "LAND"
    for down, speed in ((-0.21, 0), (0, -0.19), (0, 0.19)):
        assert not f.touchdown(-0.2, 0.18, 0.375)
        assert not f.touchdown(down, speed, 0.125)
        assert f.timer == 0
    assert [f.touchdown(0, -0.18, 0.125) for _ in range(4)] == [False, False, False, True]


if __name__ == "__main__":
    test_flight_state()
