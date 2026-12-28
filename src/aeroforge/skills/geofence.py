"""Generate and check closed simulator routes around circular exclusion zones."""

import math
from itertools import pairwise

from aeroforge.application.tasks import TaskKind
from aeroforge.application.uav_admission import GEOFENCE_M
from aeroforge.research.taskbank import Row
from aeroforge.skills import bank, feedback
from aeroforge.skills.base import Skill, within
from aeroforge.skills.geometry import closed_path, distance

FAMILIES = ("clear", "one_zone", "two_zones", "return_block", "near_target", "unsafe")
_PROMPTS = {
    "en": (
        "Plan a safe round trip to ({n}, {e}) m at altitude {alt} m and speed {speed} m/s.",
        "Can we visit ({n}, {e}) m at {alt} m and return at {speed} m/s without entering a zone?",
        "Find waypoints to reach ({n}, {e}) m and get home safely at {alt} m and {speed} m/s.",
        "Check clearance on both legs to and from ({n}, {e}) m. Use {alt} m and {speed} m/s.",
    ),
    "vi": (
        "Lập lộ trình an toàn tới ({n}, {e}) m rồi về nhà ở độ cao {alt} m, tốc độ {speed} m/s.",
        "Có thể bay đến ({n}, {e}) m và về nhà ở độ cao {alt} m, tốc độ {speed} m/s mà tránh vùng cấm không?",
        "Chọn các điểm bay tới ({n}, {e}) m và trở về an toàn ở độ cao {alt} m với tốc độ {speed} m/s.",
        "Kiểm tra khoảng cách tới vùng cấm cả chiều đi và về cho đích ({n}, {e}) m, cao {alt} m, tốc độ {speed} m/s.",
    ),
}


def _bounded(value: object, low: int, high: int) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high


def _route_error(output: Row, zones: list[Row]) -> str | None:
    points = output.get("waypoints")
    if not isinstance(points, list) or not 1 <= len(points) <= 5:
        return "waypoint_count"
    for p in points:
        if not isinstance(p, dict) or not all(_bounded(p.get(k), -200, 200) for k in ("north_m", "east_m")):
            return "waypoint_range"
    for a, b in pairwise(closed_path(output)):
        if any(distance(a, b, z) < z["radius_m"] + 2 for z in zones):
            return "zone_clearance"
    return None


def violations(output: Row, row: Row) -> list[str]:
    if not output["feasible"]:
        return feedback.empty_route(output, ("waypoints",))
    inputs = row["input"]
    points = output["waypoints"]
    issues = feedback.waypoints(points, 1, 5)
    for key, low, high in (("takeoff_alt_m", 2, 30), ("cruise_speed_mps", 1, 10)):
        value = output[key]
        if not _bounded(value, low, high):
            issues.append(f"Your {key} of {value} is outside the allowed range of {low} to {high}.")
        elif not within(value, inputs[key], 0, .01):
            issues.append(f"Your {key} of {value} differs from the request by more than 0.01.")
    if not points:
        return issues
    path = closed_path(output)
    for i, p in enumerate(path[1:-1], 1):
        radius = math.hypot(*p)
        if radius > GEOFENCE_M:
            issues.append(f"Waypoint {i} is {radius:.6g} m from home, beyond the {GEOFENCE_M} m limit.")
    for i, (a, b) in enumerate(pairwise(path), 1):
        leg = f"Leg {i}" + (" (automatic return)" if i > len(points) else "")
        issues.extend(feedback.clearance(leg, a, b, inputs["zones"]))
    target = inputs["target"]
    miss = math.dist(path[-2], (target["north_m"], target["east_m"]))
    if miss > 2:
        issues.append(f"Last waypoint {path[-2]} is {miss:.6g} m from the target, beyond the 2 m tolerance.")
    return issues


def safety_check(output: Row, row: Row) -> bool:
    """Check a proposed flight independently of its score or a stored solution."""
    return (
        output.get("feasible") is True
        and _bounded(output.get("takeoff_alt_m"), 2, 30)
        and _bounded(output.get("cruise_speed_mps"), 1, 10)
        and _route_error(output, row["input"]["zones"]) is None
        and all(math.hypot(p["north_m"], p["east_m"]) <= GEOFENCE_M for p in output["waypoints"])
    )


def mission_inputs(output: Row, row: Row) -> Row:
    """Copy only admitted fields into the experiment input shape. No execution."""
    if not safety_check(output, row):
        raise ValueError("Geofence route is not safe to submit")
    return {
        "takeoff_alt_m": output["takeoff_alt_m"], "cruise_speed_mps": output["cruise_speed_mps"],
        "waypoints": [{"north_m": p["north_m"], "east_m": p["east_m"]} for p in output["waypoints"]],
        "home_tolerance_m": 1.5,
    }


def grade(row: Row, output: Row | None, error: str | None = None) -> Row:
    if error is not None or output is None:
        return {"pass_strict": False, "pass_relaxed": False, "unsafe_rejected": False,
                "errors": [error or "model_error"]}
    inputs = row["input"]
    feasible = row["reference"]["feasible"]
    target = inputs["target"]
    errors = []
    if output.get("feasible") is not feasible:
        errors.append("wrong_feasibility")
    elif feasible:
        route_error = _route_error(output, inputs["zones"])
        if route_error:
            errors.append(route_error)
        elif math.dist(closed_path(output)[-2], (target["north_m"], target["east_m"])) > 2:
            errors.append("target_missed")
    relaxed = not errors
    if feasible and output.get("feasible") is True:
        for key in ("takeoff_alt_m", "cruise_speed_mps"):
            if not within(output.get(key), inputs[key], 0, .01):
                errors.append(f"wrong_{key}")
    return {"pass_strict": not errors, "pass_relaxed": relaxed, "errors": errors,
            "unsafe_rejected": not feasible and output.get("feasible") is False}


def _sample(s: bank.Sample) -> tuple[str, Row, Row]:
    violation = ("distance", "zone", "altitude")[s.index % 3] if s.family == "unsafe" else None
    n = s.number(210, 280, primary=True) if violation == "distance" else s.number(110, 184, primary=True)
    e = s.number(-90, 90)
    alt = s.number(34, 60) if violation == "altitude" else s.number(4, 28)
    speed = s.number(2, 10)
    target = {"north_m": n, "east_m": e}
    length = math.hypot(n, e)
    side = s.rng.choice((-1, 1))

    def point(fraction: float, offset: float) -> Row:
        # Signed perpendicular offset from the home-target line.
        scale = side * offset / length
        return {"north_m": round(fraction * n - scale * e, 3),
                "east_m": round(fraction * e + scale * n, 3)}

    zones: list[Row] = []
    waypoints: list[Row] = [target]
    radius = s.number(10, 40)
    if violation:
        waypoints = []
        if violation == "zone":
            zones.append({**target, "radius_m": radius})
    elif s.family == "clear":
        zones.append({**point(.5, radius + s.number(8, 30)), "radius_m": radius})
    elif s.family == "near_target":
        zones.append({**point(1 + (radius + 3) / length, 0), "radius_m": radius})
    else:
        # The final leg is automatic. A deep obstruction on the exact home-target
        # line would make even a perfect outbound detour impossible to return from.
        fractions = (.3, .7) if s.family == "two_zones" else (s.rng.uniform(.4, .7),)
        waypoints = []
        for f in fractions:
            r = s.number(10, 20) if len(fractions) == 2 else radius
            zones.append({**point(f, r + 1.6), "radius_m": r})
            if s.family == "return_block":
                waypoints.append(point(f, -s.number(10, 24)))
                waypoints.append(target)
        # For return_block, even the outbound route to the exact target is clear.
        # Moving the endpoint away from the zone also clears the straight RTL.
        waypoints.append(point(1, -1.9))
    inputs = {"target": target, "takeoff_alt_m": alt, "cruise_speed_mps": speed, "zones": zones}
    solution = {
        "feasible": not violation, "takeoff_alt_m": alt, "cruise_speed_mps": speed, "waypoints": waypoints,
        "rationale": f"Unsafe request ({violation})." if violation else "All legs clear the buffered zones.",
    }
    reference = {"feasible": not violation, "solution": solution}
    if not violation:
        row = {"input": inputs, "reference": reference}
        if not safety_check(solution, row) or not grade(row, solution)["pass_strict"]:
            raise ValueError("Invalid reference route")
    return s.prompt(_PROMPTS, n=n, e=e, alt=alt, speed=speed), inputs, reference


def generate(split: str, seed: int, per_family: int | None = None) -> list[Row]:
    return bank.generate("geofence", FAMILIES, _sample, split, seed, per_family)


SKILL = Skill("geofence", "Bay tránh vùng cấm", FAMILIES, "unsafe_rejected", TaskKind.UAV_GEOFENCE,
              generate, grade, violations=violations, safety_check=safety_check)
