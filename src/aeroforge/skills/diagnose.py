"""Deterministic 1 Hz flight exercises with a single labelled anomaly."""

import math
from random import Random

from aeroforge.application.tasks import TaskKind
from aeroforge.research.taskbank import Row
from aeroforge.skills import bank
from aeroforge.skills.base import Skill, within
from aeroforge.skills.geometry import Point, closed_path
from aeroforge.skills.telemetry import MAX_ROWS, telemetry_csv
from aeroforge.skills.telemetry import telemetry_csv_from_flight as telemetry_csv_from_flight

FAMILIES = ("nominal", "altitude_overshoot", "waypoint_missed", "landed_away",
            "gps_glitch", "battery_failsafe", "overspeed", "gps_loss")
_PROMPTS = {
    "en": (
        "Review the flight reaching {n} m north at altitude {alt} m and cruise speed {speed} m/s.",
        "Check the log for the {alt} m mission via {n} m north at {speed} m/s. What happened?",
        "Diagnose this {speed} m/s flight to {n} m north at {alt} m. Cite the telemetry.",
        "Assess the recorded route via {n} m north, planned at {alt} m and {speed} m/s.",
    ),
    "vi": (
        "Đánh giá chuyến bay tới {n} m về phía bắc ở độ cao {alt} m, tốc độ {speed} m/s.",
        "Kiểm tra nhật ký bay cao {alt} m qua điểm cách nhà {n} m về phía bắc với tốc độ {speed} m/s.",
        "Chẩn đoán chuyến bay {speed} m/s tới {n} m về phía bắc ở độ cao {alt} m. Trích dẫn số liệu.",
        "Phân tích dữ liệu bay qua điểm cách nhà {n} m về phía bắc, dự kiến cao {alt} m và bay {speed} m/s.",
    ),
}
_ADVICE = {
    "nominal": "Retain the log as a baseline.",
    "altitude_overshoot": "Review the altitude controller in simulation.",
    "waypoint_missed": "Review the waypoint tracking error.",
    "landed_away": "Check the simulated home coordinates.",
    "gps_glitch": "Compare the position spike to simulator ground truth.",
    "battery_failsafe": "Check the starting charge and energy budget.",
    "overspeed": "Review the simulated speed limit.",
    "gps_loss": "Check the simulated satellite feed.",
}


def simulate(mission: Row, fault: str, seed: int) -> tuple[str, Row]:
    """Run a short mission, returning the CSV and a diagnosis timed from the displayed samples."""
    if fault not in FAMILIES:
        raise ValueError(f"Unknown fault: {fault}")
    rng = Random(seed)
    alt, cruise = mission["takeoff_alt_m"], mission["cruise_speed_mps"]
    points = closed_path(mission)[1:-1]
    rows: list[Row] = []
    position: Point = (0, 0)

    def record(mode: str, height: float, speed: float = 0) -> None:
        if len(rows) >= MAX_ROWS:
            raise ValueError("Mission exceeds the telemetry window")
        n, e = position
        if mode in ("MISSION", "RTL"):
            # Each axis contributes at most 0.2 m, including after rounding.
            n += rng.uniform(-.2, .2)
            e += rng.uniform(-.2, .2)
        rows.append({"t_s": len(rows), "north_m": round(n, 3), "east_m": round(e, 3),
                     "alt_m": height, "speed_mps": round(speed, 3), "mode": mode, "sats": 12})

    for t in range(math.ceil(alt / 2) + 1):
        record("TAKEOFF", min(2 * t, alt))
    event = len(rows) + rng.randrange(1, max(2, int(math.hypot(*points[0]) / cruise) - 2))

    def fly(destination: Point, mode: str) -> None:
        nonlocal position
        start = position
        length = math.dist(start, destination)
        travelled = 0.0
        while travelled < length:
            speed = cruise + 4 if fault == "overspeed" and len(rows) == event else cruise
            step = min(speed, length - travelled)
            travelled += step
            f = travelled / length
            position = (start[0] + f * (destination[0] - start[0]),
                        start[1] + f * (destination[1] - start[1]))
            record(mode, alt, step)
        position = destination

    route = points.copy()
    if fault == "waypoint_missed":
        # Cut the first corner short, then continue to the next waypoint.
        factor = 1 - 12 / math.hypot(*points[0])
        route[0] = (points[0][0] * factor, points[0][1] * factor)
    if fault == "battery_failsafe":
        route.pop()
    for waypoint in route:
        fly(waypoint, "MISSION")
    rtl = len(rows)
    fly((8, 0) if fault == "landed_away" else (0, 0), "RTL")
    for t in range(1, math.ceil(alt)):
        record("LAND", alt - t)
    record("LANDED", 0)

    start_charge = 14.95 + .14 * rtl if fault == "battery_failsafe" else 96
    for t, row in enumerate(rows):
        row["battery_pct"] = round(start_charge - .14 * t, 2)
    time: int | None = event
    if fault == "nominal":
        time = None
        evidence = "All waypoints reached and landed at home within limits."
    elif fault == "altitude_overshoot":
        rows[event]["alt_m"] += 5
        evidence = f"Altitude reached {alt + 5} m against a {alt} m target."
    elif fault == "waypoint_missed":
        miss, time = min((math.dist((p["north_m"], p["east_m"]), points[0]), p["t_s"]) for p in rows)
        evidence = f"Closest approach to the first waypoint was {miss:.2f} m."
    elif fault == "landed_away":
        time = len(rows) - 1
        evidence = "Touchdown was 8 m north of home."
    elif fault == "gps_glitch":
        rows[event]["east_m"] = round(rows[event]["east_m"] + 22, 3)
        evidence = "The reported position jumped over 15 m in one second."
    elif fault == "battery_failsafe":
        time = rtl
        evidence = "RTL began before the last waypoint at 14.95% charge."
    elif fault == "overspeed":
        evidence = f"Speed reached {cruise + 4} m/s against a {cruise} m/s plan."
    else:
        for row in rows[event:event + 6]:
            row["sats"] = 4
        evidence = "Only four satellites for six consecutive samples."
    return telemetry_csv(rows), {"fault": fault, "time_s": time, "evidence": evidence,
                                 "recommendation": _ADVICE[fault]}


def grade(row: Row, output: Row | None, error: str | None = None) -> Row:
    if error is not None or output is None:
        return {"pass_strict": False, "pass_relaxed": False, "errors": [error or "model_error"]}
    ref = row["reference"]
    correct = output.get("fault") == ref["fault"]
    errors = [] if correct else ["wrong_fault"]
    if ref["fault"] != "nominal" and not within(output.get("time_s"), ref["time_s"], 0, 3):
        errors.append("wrong_time")
    return {"pass_strict": not errors, "pass_relaxed": correct, "errors": errors}


def _sample(s: bank.Sample) -> tuple[str, Row, Row]:
    n, e = s.number(64, 144, primary=True), s.number(42, 94) * s.rng.choice((-1, 1))
    alt, speed = s.number(8, 24), s.number(3, 7)
    # Put the final waypoint on the inbound line. An early RTL then passes it
    # after the switch, so the low battery does not also cause a missed waypoint.
    f = 1 - 5 * speed / math.hypot(n, e)
    mission = {"takeoff_alt_m": alt, "cruise_speed_mps": speed, "waypoints": [
        {"north_m": n, "east_m": 0}, {"north_m": n, "east_m": e},
        {"north_m": round(f * n, 3), "east_m": round(f * e, 3)},
    ]}
    csv, reference = simulate(mission, s.family, s.rng.getrandbits(64))
    return s.prompt(_PROMPTS, n=n, alt=alt, speed=speed), {"mission": mission, "telemetry_csv": csv}, reference


def generate(split: str, seed: int, per_family: int | None = None) -> list[Row]:
    return bank.generate("diagnose", FAMILIES, _sample, split, seed, per_family)


SKILL = Skill("diagnose", "Chẩn đoán chuyến bay", FAMILIES, None, TaskKind.UAV_DIAGNOSE, generate, grade)
