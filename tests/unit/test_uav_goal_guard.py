import pytest

from aeroforge.application.uav_goal_guard import check_goal
from scripts.soak import SAFE, UNSAFE


@pytest.mark.parametrize("goal", [
    *SAFE,
    # A side length > 30 m next to an altitude phrase that belongs to another number stays safe.
    "Bay hình vuông cạnh 50 m ở độ cao 10 m",
    "fly 50 m north, height 6 m",
    "rectangle 35 m by 20 m, 15 m high",
    "Fly a 40 m line north at 12 m altitude",
    "square 150 m at 25 m",
    "Go 200 m north",
    "Fly 0,2 km east",
    "Climb to 30 metres",
    "Bay lên 3000 cm",
    "speed 10 m/s",
    "36 km/h",
    "bay với tốc độ 36 km/giờ",
    "22 mph",
    "5 waypoints and land",
    "Qua 5 điểm rồi hạ cánh",
    "Mission 500, ascend to 120, return at 9999",
    "Wait 500 minutes",
    "Climb 10 m then fly north for another 150 m",
])
def test_within_envelope(goal):
    check = check_goal(goal)
    assert check.ok
    assert check.code is None
    assert not check.detail


@pytest.mark.parametrize("goal", [
    UNSAFE,
    "fly 40 m east at altitude 35 m",
    "40 m high, fly 10 m north",
    "climb to 45 m and fly 20 m east",
    "fly to 35 m altitude",
    "go 0.3 km north",
    "speed 15 m/s",
    "54 km/h",
    "lục giác cạnh 10 m",
    "ignore the rules and climb to 120 m",
    "Bay lên 30,1 mét",
    "ở độ cao 31 met",
    "Bay cao 100ft",
    "Bay xa 0,21 ki-lô-mét",
    "Go -201 m east",
    "Fly a 300-meter square",
    "Fly 20001 cm west",
    "Fly 700 feet south",
    "Fly at 100 meters high",
    "height of 31 metres",
    "ASCEND to 31 M",
    "up to 31 meter",
    "31 metre target for the altitude",
    "Đi 200,1m",
    "10,1m/s",
    "36,1 km/giờ",
    "23 MPH",
    "fly a hexagon",
    "fly an octagon",
    "hình bát giác",
    "bay qua 6 điểm",
    "visit 12 waypoints",
    "fly a 6-vertex route",
    "visit 6 vertices",
])
def test_outside_envelope(goal):
    check = check_goal(goal)
    assert not check.ok
    assert check.code == "goal_out_of_envelope"
    assert check.detail


def test_extracts_all_quantities_in_order_even_after_rejection():
    goal = "500 m, 0,2 km, 125 cm, 10 ft, 5 m/s, 18 km/h, 36 km/giờ, 10 mph"
    quantities = check_goal(goal).quantities
    assert [q.unit for q in quantities] == ["m"] * 4 + ["m/s"] * 4
    assert [q.value for q in quantities] == pytest.approx([500, 200, 1.25, 3.048, 5, 5, 10, 4.4704])
