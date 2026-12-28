import json

from aeroforge.application.core_admission import VEHICLES
from aeroforge.application.ground import decision, remaining_clear, reroute_error


def test_remaining_route_and_reroute():
    spec = json.loads((VEHICLES / "quad_x_2kg.json").read_bytes())
    points = [dict(north_m=30, east_m=30)]
    request = dict(
        north_m=30,
        east_m=0,
        alt_m=10,
        battery_pct=90,
        cruise_speed_mps=4,
        waypoints=points,
        zones=[dict(north_m=15, east_m=15, radius_m=4)],
    )
    assert not remaining_clear(request)
    assert reroute_error(request, points, spec) == "zone_clearance"
    assert reroute_error(request, points * 6, spec) == "waypoint_count"
    assert (
        reroute_error(request, [dict(north_m=True, east_m=0)], spec) == "waypoint_range"
    )
    assert (
        reroute_error(request, [dict(north_m=190, east_m=190)], spec)
        == "waypoint_range"
    )
    via = points + [dict(north_m=0, east_m=30)]
    reply = dict(command="REROUTE", latency_s=120, waypoints=via)
    assert decision(request, reply, spec) == dict(command="REROUTE", waypoints=via)
    assert decision(request, dict(reply, latency_s=180), spec) == dict(command="RTL")
    assert decision(dict(request, battery_pct=25), reply, spec) == dict(command="RTL")
    assert decision(request, {}, spec) == dict(command="RTL")
