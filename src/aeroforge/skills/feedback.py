"""Rule feedback shared by route skills. Only inspect the proposed route and public inputs."""

from aeroforge.research.taskbank import Row
from aeroforge.skills.base import within
from aeroforge.skills.geometry import Point, distance


def empty_route(output: Row, lists: tuple[str, ...], estimates: tuple[str, ...] = ()) -> list[str]:
    decision = output.get("decision", "feasible=false")
    issues = []
    for key in lists:
        if entries := output.get(key):
            issues.append(f"{decision} requires empty {key} but you supplied {len(entries)} entries.")
    for key in estimates:
        if not within(output.get(key), 0, 0):
            issues.append(f"{decision} requires zero {key} but you supplied {output.get(key)}.")
    return issues


def waypoints(points: list[Row], low: int, high: int, prefix: str = "") -> list[str]:
    issues = []
    if not low <= len(points) <= high:
        issues.append(f"{prefix}The route has {len(points)} waypoints outside the allowed count of {low} to {high}.")
    for i, p in enumerate(points, 1):
        for key in ("north_m", "east_m"):
            if not -200 <= p[key] <= 200:
                issues.append(f"{prefix}Waypoint {i} has {key} of {p[key]} m outside the range -200 to 200 m.")
    return issues


def clearance(leg: str, a: Point, b: Point, zones: list[Row]) -> list[str]:
    issues = []
    for zone in zones:
        measured = distance(a, b, zone)
        radius = zone["radius_m"]
        if measured < radius + 2:
            centre = (zone["north_m"], zone["east_m"])
            issues.append(f"{leg} from {a} to {b} passes {measured:.6g} m from the zone centre at {centre} "
                          f"with radius {radius} m, below the required {radius + 2:g} m (radius plus 2 m).")
    return issues


def estimates(output: Row, **measured: float) -> list[str]:
    issues = []
    for key, value in measured.items():
        tolerance = 2 if key == "est_arrival_soc_pct" else .05 * value
        if not within(output.get(key), value, 0, tolerance + 1e-10):
            issues.append(f"{key} does not match your own route, so recompute it.")
    return issues
