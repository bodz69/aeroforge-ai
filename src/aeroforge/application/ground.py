"""Pure on-ground rules. All positions and charge come from vehicle reports.

A report names the place where the vehicle hovers. The 2 m margin covers the hover itself.
"""

import math
from itertools import pairwise

from aeroforge.application.core_admission import Row
from aeroforge.skills.geometry import Point, distance


def xy(p: Row) -> Point:
    return p["north_m"], p["east_m"]


def remaining_clear(request: Row) -> bool:
    path = [xy(request), *map(xy, request["waypoints"]), (0.0, 0.0)]
    return all(
        distance(a, b, z) >= z["radius_m"] + 2
        for a, b in pairwise(path)
        for z in request["zones"]
    )


def reroute_error(report: Row, points: object, spec: Row) -> str | None:
    if not isinstance(points, list) or not 1 <= len(points) <= 5:
        return "waypoint_count"
    for p in points:
        if (
            not isinstance(p, dict)
            or set(p) != {"north_m", "east_m"}
            or any(
                type(x) not in (int, float) or not -200 <= x <= 200 for x in p.values()
            )
            or math.hypot(*xy(p)) > 250
        ):
            return "waypoint_range"
    if not remaining_clear(dict(report, waypoints=points)):
        return "zone_clearance"
    path = [xy(report), *map(xy, points), (0.0, 0.0)]
    length = sum(math.dist(a, b) for a, b in pairwise(path))
    # K4's conservative power model, already airborne at the reported altitude.
    seconds = 1.1 * (
        length / report["cruise_speed_mps"]
        + max(0.0, report["alt_m"])
        + 3 * (len(points) + 1)
        + 6
    )
    n = {"quad_x": 4, "hexa_x": 6}[spec["frame"]]
    prop = spec["prop"]
    power = (
        n
        * prop["k_torque"]
        * (9.80665 * spec["mass_kg"] / (n * prop["k_thrust"])) ** 1.5
        / spec["motor"]["efficiency"]
    )
    pack = spec["battery"]
    wh = 3.7 * pack["cells"] * pack["capacity_mah"] / 1000
    if not seconds * 1.25 * power / 3600 <= wh * (report["battery_pct"] - 25) / 100:
        return "energy_reserve"
    return None


def decision(report: Row, reply: Row, spec: Row) -> Row:
    """Apply the final answer after any external repair and the simulated wait."""
    latency = reply.get("latency_s", -1)
    if type(latency) in (int, float) and 0 <= latency < 180:
        command = reply.get("command")
        if command in ("RTL", "LAND") and set(reply) == {"command", "latency_s"}:
            return dict(command=command)
        if (
            command == "REROUTE"
            and set(reply) == {"command", "latency_s", "waypoints"}
            and not reroute_error(report, reply["waypoints"], spec)
        ):
            return dict(command=command, waypoints=reply["waypoints"])
    return dict(command="RTL")
