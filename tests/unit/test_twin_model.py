import math
from itertools import pairwise

import pytest

from aeroforge.skills.geometry import distance
from aeroforge.twin import model, plan


def test_hand_calculated_power_and_energy():
    uav = {"mass_kg": 1, "payload_kg": 3, "power_w": 90, "alt_m": 15, "battery_wh": 40,
           "soc_pct": 75, "reserve_pct": 20, "cruise_airspeed_mps": 10}
    assert model.cruise_power(uav) == 720
    assert model.landing_energy(uav) == 3
    assert model.usable_energy(uav) == 22
    assert model.leg_time((0, 0), (30, 40), 10, (0, 0)) == 5
    assert model.leg_energy((0, 0), (30, 40), uav, (0, 0)) == 1
    assert model.leg_energy((1, 1), (1, 1), uav, (0, 0)) == 0


@pytest.mark.parametrize(("wind", "speed"), [((-6, 0), 4), ((6, 0), 16), ((0, 6), 8), ((1, 6), 9)])
def test_holding_track(wind, speed):
    assert model.ground_speed(10, wind, (1, 0)) == pytest.approx(speed)


@pytest.mark.parametrize("wind", [(6, 8), (11, 0), (-12, 5)])
def test_unflyable_wind(wind):
    with pytest.raises(ValueError):
        model.ground_speed(10, wind, (1, 0))


def test_symmetric_detour_optimum():
    zone = {"north_m": 0, "east_m": 0, "radius_m": 10}
    start, end = (-30, 0), (30, 0)
    bends, length = plan.shortest_path(start, end, [zone])
    # Only the north/south-axis reflection pair of apex vertices can see both endpoints.
    radius = 13 / math.cos(math.pi / 16)
    assert len(bends) == 1
    assert abs(bends[0][1]) == pytest.approx(radius)
    assert length == pytest.approx(2 * math.hypot(30, radius))
    assert all(distance(a, b, zone) >= 12 for a, b in pairwise([start, *bends, end]))
    assert plan.shortest_path(start, end, []) == ([], 60)
    for a, b in ((start, (12.5, 0)), ((0, 0), end)):
        with pytest.raises(ValueError, match="inflated"):
            plan.shortest_path(a, b, [zone])


def test_multiple_zones():
    zones = [{"north_m": n, "east_m": e, "radius_m": 16} for n, e in ((-35, 8), (35, -8))]
    start, end = (-90, 0), (90, 0)
    bends, length = plan.shortest_path(start, end, zones)
    legs = list(pairwise([start, *bends, end]))
    assert length == pytest.approx(sum(math.dist(a, b) for a, b in legs))
    assert all(distance(a, b, z) >= 18 for a, b in legs for z in zones)
