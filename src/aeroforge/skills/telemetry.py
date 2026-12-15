"""Common 1 Hz CSV format for synthetic and recorded simulator flights."""

import csv
import json
import math
import sqlite3
from io import StringIO

from aeroforge.application.artifacts import ArtifactCAS
from aeroforge.application.control_plane import experiment_artifacts
from aeroforge.research.taskbank import Row

COLUMNS = ("t_s", "north_m", "east_m", "alt_m", "speed_mps", "battery_pct", "mode", "sats")
MAX_ROWS = 240


def telemetry_csv(rows: list[Row]) -> str:
    if not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError("Expected 1 to 240 telemetry samples")
    stream = StringIO()
    writer = csv.DictWriter(stream, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def _mode(sample: Row) -> str | None:
    mode = sample.get("flight_mode")
    if mode is None:
        return None
    state = sample.get("landed_state")
    if state == "ON_GROUND" and mode != "TAKEOFF":
        return "LANDED"
    if state == "LANDING":
        return "LAND"
    if mode in ("TAKEOFF", "MISSION", "RTL", "LAND", "LANDED"):
        return str(mode)
    return {"RETURN_TO_LAUNCH": "RTL", "HOLD": "MISSION"}.get(mode)


def _numeric(value: object) -> bool:
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def telemetry_csv_from_flight(db: sqlite3.Connection, cas: ArtifactCAS, task_id: str) -> str:
    """Sample nearest readings at integer seconds from the first positioned sample."""
    finished = db.execute(
        """SELECT 1 FROM tasks WHERE id = ? AND idempotency_key = 'orchestrator:uav_experiment:' || id
           AND state IN ('COMPLETED', 'FAILED', 'CANCELLED', 'DEAD_LETTER')""", (task_id,),
    ).fetchone()
    if not finished:
        raise ValueError("Expected a finished UAV experiment")
    _, hashes = experiment_artifacts(db, cas, task_id)
    digest = hashes.get("evidence/telemetry.jsonl")
    if not digest:
        raise ValueError("No telemetry for this experiment")

    samples: list[Row] = []
    for line in cas.get(digest).splitlines():
        if not line.strip():
            continue
        sample = json.loads(line)
        if not all(_numeric(sample.get(k)) for k in ("t", "north", "east", "rel_alt")):
            continue  # Position streams can be null during startup.
        if samples and sample["t"] < samples[-1]["t"]:
            raise ValueError("Non-monotonic telemetry time")
        samples.append(sample)
    if not samples:
        raise ValueError("No positioned telemetry samples")

    start = samples[0]["t"]
    rows: list[Row] = []
    i = 0
    for t in range(min(MAX_ROWS, math.floor(samples[-1]["t"] - start) + 1)):
        while i + 1 < len(samples) and samples[i]["t"] + samples[i + 1]["t"] <= 2 * (start + t):
            i += 1
        p = samples[i]
        if _numeric(p.get("vx")) and _numeric(p.get("vy")):
            speed = math.hypot(p["vx"], p["vy"])
        elif rows:
            speed = math.hypot(p["north"] - rows[-1]["north_m"], p["east"] - rows[-1]["east_m"])
        else:
            speed = 0.0
        rows.append({
            "t_s": t, "north_m": round(p["north"], 3), "east_m": round(p["east"], 3),
            "alt_m": round(p["rel_alt"], 3), "speed_mps": round(speed, 3),
            "battery_pct": p.get("battery"), "mode": _mode(p), "sats": p.get("sats"),
        })
    return telemetry_csv(rows)
