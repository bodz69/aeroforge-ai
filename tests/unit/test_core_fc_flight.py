import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_flight() -> None:
    from unittest.mock import patch

    from aeroforge.core.fc.flight import Flight

    z = (0, 0, 0)
    h = (0, 0, -8)
    a, b = (25, 0, -8), (25, 25, -8)
    f = Flight([a, b], 8)
    assert f.mode == "DISARMED"
    with patch.dict("aeroforge.core.fc.mode_table.TRANSITIONS", {"DISARMED": ()}):
        try:
            f.arm()
        except ValueError:
            assert f.mode == "DISARMED"
        else:
            raise AssertionError("arm denial ignored")
    f.arm()
    assert f.mode == "ARMED"
    try:
        f.arm()
    except ValueError:
        pass
    else:
        raise AssertionError("double arm")
    for pos, target, events, mode in (
        (z, h, [("takeoff", "start")], "TAKEOFF"),
        (z, h, [], "TAKEOFF"),
        (h, a, [("takeoff", "end"), ("waypoint_1", "start")], "MISSION"),
        (a, b, [("waypoint_1", "end"), ("waypoint_2", "start")], "MISSION"),
        (b, b, [("waypoint_2", "end")], "HOLD"),
        (b, h, [("return_to_launch", "start")], "RTL"),
        (h, (0, 0, 1), [], "LAND"),
    ):
        assert f.step(pos, z, 0.125) == (target, events)
        assert f.mode == mode
    for pos, vel in (
        (z, z),
        (z, (0, 0, 0.2)),
        (z, z),
        ((0, 0, -0.21), z),
        (z, z),
        (z, z),
        (z, z),
    ):
        assert f.step(pos, vel, 0.125)[1] == [] and f.mode == "LAND"
    assert f.step(z, z, 0.125) == (z, [("return_to_launch", "end")])
    assert f.mode == "DISARMED" and f.index == 2
    assert f.step(z, z, 0.125) == (z, [])


if __name__ == "__main__":
    test_flight()
