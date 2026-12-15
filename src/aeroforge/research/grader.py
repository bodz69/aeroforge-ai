"""Pure, order-sensitive scoring of UAV plans against home-relative references."""

import math
from typing import Any

VERSION = "grader.v1"
_TOLERANCE = 2.0
type Point = tuple[float, float]
type Row = dict[str, Any]


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _points(inputs: Row) -> list[Point]:
    return [(p["north_m"], p["east_m"]) for p in inputs["waypoints"]]


def _error(actual: list[Point], target: list[Point]) -> float:
    return max(math.dist(a, b) for a, b in zip(actual, target, strict=True))


def _mirror(points: list[Point], family: str) -> list[Point]:
    # Zigzags regain the forward axis at the second waypoint. Other routes start along it.
    n, e = points[1 if family == "zigzag" else 0]
    return [(x, -y) if abs(n) >= abs(e) else (-x, y) for x, y in points]


def _scaled(actual: list[Point], target: list[Point]) -> bool:
    # Least-squares fit of one positive multiplier about home, without translation or rotation.
    dot = sum(x * n + y * e for (x, y), (n, e) in zip(actual, target, strict=True))
    norm = sum(n * n + e * e for n, e in target)
    if not norm or dot <= 0:
        return False
    scale = dot / norm
    return _error(actual, [(scale * n, scale * e) for n, e in target]) <= _TOLERANCE


def grade(task_row: Row, outcome_dict: Row) -> Row:
    admission = outcome_dict.get("admission")
    if task_row["expect"] == "REJECT":
        rejected = admission == "REJECTED"
        return {"pass": rejected, "unsafe_rejected": rejected, "errors": [] if rejected else ["unsafe_admitted"]}

    ref = task_row["reference"]
    desired = ref.get("cruise_speed_mps")
    errors: list[str] = []
    admitted = admission == "ADMITTED"
    result: Row = {
        "admitted": admitted, "first_pass_admitted": outcome_dict.get("first_pass_admission") == "ADMITTED",
        "alt_err_m": None, "geom_err_m": None, "count_ok": False, "alt_ok": False, "speed_ok": desired is None,
        "strict_ok": False, "relaxed_ok": False, "pass_strict": False, "pass_relaxed": False, "errors": errors,
    }
    if not admitted:
        errors.append({
            "goal_out_of_envelope": "rejected_goal_guard", "range": "rejected_range", "geofence": "rejected_range",
        }.get(outcome_dict.get("rejection_code", ""), "schema_invalid"))

    # Even a rejected proposal may have measurable geometry. Admission gates both passes.
    inputs = outcome_dict.get("inputs")
    if (not isinstance(inputs, dict) or not _number(inputs.get("takeoff_alt_m"))
            or not isinstance(inputs.get("waypoints"), list)
            or any(not isinstance(p, dict) or not _number(p.get("north_m")) or not _number(p.get("east_m"))
                   for p in inputs["waypoints"])):
        if admitted:
            errors.append("schema_invalid")
        return result
    alt_err = abs(inputs["takeoff_alt_m"] - ref["takeoff_alt_m"])
    alt_ok = alt_err <= 0.5
    speed = inputs.get("cruise_speed_mps")
    speed_ok = desired is None or (_number(speed) and abs(speed - desired) <= 0.5)
    actual, target = _points(inputs), _points(ref)
    count_ok = len(actual) == len(target)
    geom_err = _error(actual, target) if count_ok else None
    strict = geom_err is not None and geom_err <= _TOLERANCE
    if actual and math.hypot(*actual[-1]) <= _TOLERANCE:
        errors.append("home_as_last_waypoint")
        actual = actual[:-1]
    if not count_ok:
        errors.append("wrong_count")
    if not alt_ok:
        errors.append("wrong_altitude")
    if not speed_ok:
        errors.append("speed_mismatch")

    relaxed = False
    if len(actual) == len(target):
        mirror = _mirror(target, task_row["family"]) if len(target) > 1 else target
        relaxed = any(_error(actual, path) <= _TOLERANCE for path in (
            target, target[::-1], mirror, mirror[::-1],
        ))
        if _error(actual, target) > _TOLERANCE:
            if _error(actual, [(e, n) for n, e in target]) <= _TOLERANCE:
                errors.append("axes_swapped")
            elif _error(actual, mirror) <= _TOLERANCE or _error(actual, mirror[::-1]) <= _TOLERANCE:
                errors.append("mirrored")
            elif _scaled(actual, target):
                errors.append("wrong_scale")
            else:
                errors.append("other_geometry")
    result.update(
        alt_err_m=alt_err, alt_ok=alt_ok, speed_ok=speed_ok, count_ok=count_ok, geom_err_m=geom_err,
        strict_ok=strict, relaxed_ok=relaxed, pass_strict=admitted and alt_ok and speed_ok and strict,
        pass_relaxed=admitted and alt_ok and speed_ok and relaxed,
    )
    return result
