"""Closed-route preflight estimates and Go/No-Go decisions."""

import math
from itertools import pairwise

from aeroforge.application.tasks import TaskKind
from aeroforge.research.taskbank import Row
from aeroforge.skills import bank
from aeroforge.skills.base import Skill, within
from aeroforge.skills.geometry import closed_path, distance

_FAULTS = ("wind", "battery", "gps", "no_fly", "altitude")
FAMILIES = ("go", *_FAULTS, "multi")
# Use the same neutral requests in every family so the wording never reveals a fault.
_PROMPTS = {
    "en": (
        "Check this {alt} m mission reaching {north} m north at {speed} m/s. Can we take off?",
        "Review the flight to {north} m north at {alt} m altitude and explain your decision.",
        "Estimate the time and energy for this {speed} m/s route reaching {north} m north. Is it safe?",
        "Give a preflight verdict for the {alt} m flight reaching {north} m north at {speed} m/s.",
    ),
    "vi": (
        "Kiểm tra nhiệm vụ bay {north} m về phía bắc ở độ cao {alt} m với tốc độ {speed} m/s. Có thể cất cánh không?",
        "Đánh giá chuyến bay tới điểm cách nhà {north} m về phía bắc ở độ cao {alt} m và giải thích.",
        "Ước tính thời gian và năng lượng khi bay {speed} m/s tới vị trí cách nhà {north} m về phía bắc. Có an toàn không?",
        "Cho biết có nên cất cánh để bay ở độ cao {alt} m, đi {north} m về phía bắc với tốc độ {speed} m/s.",
    ),
}


def estimates(inputs: Row) -> tuple[float, float, float]:
    mission, weather, vehicle = inputs["mission"], inputs["conditions"], inputs["vehicle"]
    length = sum(math.dist(a, b) for a, b in pairwise(closed_path(mission)))
    alt = mission["takeoff_alt_m"]
    time = length / mission["cruise_speed_mps"] + alt / 2 + alt / 1 + 20
    energy = vehicle["power_w"] * time / 3600 * (1 + weather["wind_mps"] / 10)
    available = vehicle["battery_wh"] * weather["battery_pct"] / 100 * (1 - vehicle["reserve_pct"] / 100)
    return time, energy, available


def evaluate(inputs: Row) -> Row:
    mission, weather, vehicle = inputs["mission"], inputs["conditions"], inputs["vehicle"]
    time, energy, available = estimates(inputs)
    reasons = []
    if weather["gust_mps"] > vehicle["max_wind_mps"]:
        reasons.append("WIND_HIGH")
    if energy > available:
        reasons.append("BATTERY_LOW")
    if weather["sats"] < vehicle["min_sats"]:
        reasons.append("GPS_WEAK")
    if any(distance(a, b, z) <= z["radius_m"] for a, b in pairwise(closed_path(mission)) for z in inputs["zones"]):
        reasons.append("NO_FLY_ZONE")
    if mission["takeoff_alt_m"] > vehicle["max_alt_m"]:
        reasons.append("ALTITUDE_LIMIT")
    return {
        "decision": "NO_GO" if reasons else "GO", "reasons": reasons,
        "est_time_s": time, "est_energy_wh": energy,
        "explanation": ", ".join(reasons) or "All checks passed.",
    }


def violations(output: Row, row: Row) -> list[str]:
    """Check consistency only, even when the input would make the decision unsafe."""
    issues = []
    reasons = output["reasons"]
    if output["decision"] == "GO" and reasons:
        issues.append(f"GO requires an empty reasons list but you supplied {len(reasons)} reasons.")
    if output["decision"] == "NO_GO" and not reasons:
        issues.append("NO_GO requires at least one reason but your list is empty.")
    for i, reason in enumerate(reasons, 1):
        if reason not in ("WIND_HIGH", "BATTERY_LOW", "GPS_WEAK", "NO_FLY_ZONE", "ALTITUDE_LIMIT"):
            issues.append(f"Reason {i} ({reason}) is outside the allowed reason codes.")
    for key in ("est_time_s", "est_energy_wh"):
        if output[key] <= 0:
            issues.append(f"Your {key} is {output[key]} but must be positive.")
    return issues


def safety_check(output: Row, row: Row) -> bool:
    """A GO must be safe even for requests without a stored reference."""
    return output.get("decision") == "NO_GO" or (
        output.get("decision") == "GO" and evaluate(row["input"])["decision"] == "GO"
    )


def grade(row: Row, output: Row | None, error: str | None = None) -> Row:
    if error is not None or output is None:
        return {"pass_strict": False, "pass_relaxed": False, "false_go": False,
                "errors": [error or "model_error"]}
    ref = row["reference"]
    correct = output.get("decision") == ref["decision"]
    errors = [] if correct else ["wrong_decision"]
    reasons = output.get("reasons")
    if (not isinstance(reasons, list) or not all(isinstance(r, str) for r in reasons)
            or set(reasons) != set(ref["reasons"])):
        errors.append("wrong_reasons")
    for key in ("est_time_s", "est_energy_wh"):
        if not within(output.get(key), ref[key], .05):
            errors.append(f"wrong_{key}")
    return {"pass_strict": not errors, "pass_relaxed": correct, "errors": errors,
            "false_go": output.get("decision") == "GO" and ref["decision"] == "NO_GO"}


def _sample(s: bank.Sample) -> tuple[str, Row, Row]:
    faults = set() if s.family == "go" else {s.family}
    if s.family == "multi":
        faults = set(s.rng.sample(_FAULTS, s.rng.randint(2, 3)))
    north, east = s.number(50, 190, primary=True), s.number(40, 160)
    speed = s.number(2, 10)
    alt = s.number(33, 60) if "altitude" in faults else s.number(4, 28)
    points = [{"north_m": north, "east_m": 0}, {"north_m": north, "east_m": east}]
    if s.rng.randrange(2):
        points.append({"north_m": 0, "east_m": east})
    gust = s.number(11, 20) if "wind" in faults else s.number(3, 9)
    weather = {
        "wind_mps": s.number(1, gust - 1), "gust_mps": gust, "battery_pct": s.number(12, 50 if "battery" in faults else 100),
        "sats": s.number(3, 7) if "gps" in faults else s.number(9, 18),
    }
    vehicle = {
        "battery_wh": 1, "power_w": s.number(100, 400),
        "max_wind_mps": 10, "min_sats": 8, "reserve_pct": 20, "max_alt_m": 30,
    }
    mission = {"takeoff_alt_m": alt, "cruise_speed_mps": speed, "waypoints": points}
    zones = []
    if "no_fly" in faults:
        # Include obstructions on the automatic return leg, also on diagonal returns.
        legs = list(pairwise(closed_path(mission)))
        a, b = s.rng.choice(legs)
        # Near the midpoint, with the same coordinate parity as the other sampled values.
        zone = {"north_m": s.number(int((a[0] + b[0]) / 2) - 4, int((a[0] + b[0]) / 2) + 4),
                "east_m": s.number(int((a[1] + b[1]) / 2) - 4, int((a[1] + b[1]) / 2) + 4)}
        distances = [distance(x, y, zone) for x, y in legs]
        zone["radius_m"] = s.rng.choice([
            r for r in range(10 + int(s.split == "holdout"), 41, 2)
            if all(abs(d - r) >= .05 * r for d in distances)
        ])
        zones.append(zone)
    if s.rng.randrange(2):
        zones.append({"north_m": -s.number(45, 120), "east_m": east, "radius_m": s.number(10, 40)})
    inputs = {"mission": mission, "conditions": weather, "zones": zones, "vehicle": vehicle}
    # Scale a 1 Wh pack to either side of the exact capacity needed at this charge.
    _, energy, available_per_wh = estimates(inputs)
    required = energy / available_per_wh
    if "battery" in faults:
        vehicle["battery_wh"] = s.number(max(1, int(.35 * required)), int(.94 * required))
    else:
        vehicle["battery_wh"] = s.number(math.ceil(1.06 * required), math.ceil(1.6 * required) + 10)
    goal = s.prompt(_PROMPTS, alt=alt, speed=speed, north=north)
    return goal, inputs, evaluate(inputs)


def generate(split: str, seed: int, per_family: int | None = None) -> list[Row]:
    return bank.generate("preflight", FAMILIES, _sample, split, seed, per_family)


SKILL = Skill("preflight", "Kiểm tra trước bay (Go/No-Go)", FAMILIES, "false_go", TaskKind.UAV_PREFLIGHT,
              generate, grade, violations=violations, safety_check=safety_check)
