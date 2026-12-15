"""Validation, submission and read queries for human dashboard requests."""

import json
import math
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.skills.registry import SKILLS
from aeroforge.skills.telemetry import telemetry_csv_from_flight

type Row = dict[str, Any]
type RequestStatus = Literal["QUEUED", "RUNNING", "DONE", "FAILED", "REJECTED"]

MAX_TEXT_LEN = 1000
MAX_ZONES = 8
MAX_WAYPOINTS = 5
MAX_CSV_BYTES = 64 * 1024
MAX_QUEUED = 5

_DEFAULT_VEHICLE: dict[str, int | float] = {
    "battery_wh": 100,
    "power_w": 200,
    "max_wind_mps": 10,
    "min_sats": 8,
    "reserve_pct": 20,
    "max_alt_m": 30,
}


class ValidationError(ValueError):
    """Human request payload failed validation."""


class QueueFullError(ValueError):
    """Too many queued human requests."""


class RequestNotFound(LookupError):
    """No human request exists with the requested ID."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


@contextmanager
def _transaction(db: sqlite3.Connection) -> Iterator[None]:
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
        with db:
            yield
        return
    savepoint = "req_" + uuid4().hex
    db.execute(f"SAVEPOINT {savepoint}")
    try:
        yield
    except BaseException:
        db.execute(f"ROLLBACK TO {savepoint}")
        raise
    finally:
        db.execute(f"RELEASE {savepoint}")


def _number(
    value: object, name: str, low: float, high: float, *, strict_low: bool = False,
) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValidationError(f"{name} must be a finite number")
    too_low = value <= low if strict_low else value < low
    if too_low or value > high:
        op = ">" if strict_low else ">="
        raise ValidationError(f"{name} must be {op} {low} and <= {high}")
    return value


def _check_keys(data: dict[str, Any], required: set[str], optional: set[str], name: str) -> None:
    missing = required - data.keys()
    if missing:
        raise ValidationError(f"{name} is missing required fields: {', '.join(sorted(missing))}")
    extra = data.keys() - required - optional
    if extra:
        raise ValidationError(f"{name} has unexpected fields: {', '.join(sorted(extra))}")


def _point(raw: object, name: str) -> dict[str, int | float]:
    if not isinstance(raw, dict):
        raise ValidationError(f"{name} must be an object")
    _check_keys(raw, {"north_m", "east_m"}, set(), name)
    return {
        "north_m": _number(raw["north_m"], f"{name}.north_m", -1000, 1000),
        "east_m": _number(raw["east_m"], f"{name}.east_m", -1000, 1000),
    }


def _zones(raw: object) -> list[dict[str, int | float]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValidationError("zones must be a list")
    if len(raw) > MAX_ZONES:
        raise ValidationError(f"zones must contain at most {MAX_ZONES} items")
    result: list[dict[str, int | float]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValidationError(f"zones[{index}] must be an object")
        _check_keys(item, {"north_m", "east_m", "radius_m"}, set(), f"zones[{index}]")
        result.append({
            "north_m": _number(item["north_m"], f"zones[{index}].north_m", -1000, 1000),
            "east_m": _number(item["east_m"], f"zones[{index}].east_m", -1000, 1000),
            "radius_m": _number(item["radius_m"], f"zones[{index}].radius_m", 0, 500, strict_low=True),
        })
    return result


def _mission(raw: object, name: str = "mission") -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValidationError(f"{name} must be an object")
    _check_keys(raw, {"takeoff_alt_m", "cruise_speed_mps", "waypoints"}, set(), name)
    waypoints = raw["waypoints"]
    if not isinstance(waypoints, list) or not 1 <= len(waypoints) <= MAX_WAYPOINTS:
        raise ValidationError(f"{name}.waypoints must contain 1 to {MAX_WAYPOINTS} waypoints")
    return {
        "takeoff_alt_m": _number(raw["takeoff_alt_m"], f"{name}.takeoff_alt_m", 0, 500, strict_low=True),
        "cruise_speed_mps": _number(raw["cruise_speed_mps"], f"{name}.cruise_speed_mps", 0, 100, strict_low=True),
        "waypoints": [_point(point, f"{name}.waypoints[{i}]") for i, point in enumerate(waypoints)],
    }


def _vehicle(raw: object) -> dict[str, int | float]:
    if raw is None:
        return dict(_DEFAULT_VEHICLE)
    if not isinstance(raw, dict):
        raise ValidationError("vehicle must be an object")
    _check_keys(raw, set(), set(_DEFAULT_VEHICLE), "vehicle")
    merged = {**_DEFAULT_VEHICLE, **raw}
    return {
        "battery_wh": _number(merged["battery_wh"], "vehicle.battery_wh", 0, 10000, strict_low=True),
        "power_w": _number(merged["power_w"], "vehicle.power_w", 0, 10000, strict_low=True),
        "max_wind_mps": _number(merged["max_wind_mps"], "vehicle.max_wind_mps", 0, 100, strict_low=True),
        "min_sats": _number(merged["min_sats"], "vehicle.min_sats", 0, 50),
        "reserve_pct": _number(merged["reserve_pct"], "vehicle.reserve_pct", 0, 100),
        "max_alt_m": _number(merged["max_alt_m"], "vehicle.max_alt_m", 0, 500, strict_low=True),
    }


def _conditions(raw: object) -> dict[str, int | float]:
    if not isinstance(raw, dict):
        raise ValidationError("conditions must be an object")
    _check_keys(raw, {"wind_mps", "gust_mps", "battery_pct", "sats"}, set(), "conditions")
    return {
        "wind_mps": _number(raw["wind_mps"], "conditions.wind_mps", 0, 100),
        "gust_mps": _number(raw["gust_mps"], "conditions.gust_mps", 0, 100),
        "battery_pct": _number(raw["battery_pct"], "conditions.battery_pct", 0, 100),
        "sats": _number(raw["sats"], "conditions.sats", 0, 50),
    }


def validate_request(
    control: ControlPlane, body: dict[str, object],
) -> tuple[str, str, Row, bool, str | None]:
    """Validate and normalize a human request body.

    Returns (skill, text, normalized_input, fly, linked_flight_task_id).
    """
    extra = body.keys() - {"skill", "text", "input", "fly"}
    if extra:
        raise ValidationError(f"Unexpected request fields: {', '.join(sorted(extra))}")
    skill = body.get("skill")
    if not isinstance(skill, str) or skill not in SKILLS:
        raise ValidationError(f"skill must be one of: {', '.join(SKILLS)}")
    raw_text = body.get("text", "")
    if raw_text is None:
        raw_text = ""
    if not isinstance(raw_text, str):
        raise ValidationError("text must be a string")
    if len(raw_text) > MAX_TEXT_LEN:
        raise ValidationError(f"text must be at most {MAX_TEXT_LEN} characters")
    text = raw_text.strip()

    raw_fly = body.get("fly", False)
    if not isinstance(raw_fly, bool):
        raise ValidationError("fly must be a boolean")
    if raw_fly and skill != "plan":
        raise ValidationError("fly is only supported for the plan skill")

    raw_input = body.get("input", {})
    if raw_input is None:
        raw_input = {}
    if not isinstance(raw_input, dict):
        raise ValidationError("input must be an object")

    linked_flight: str | None = None
    if skill == "plan":
        if not text:
            raise ValidationError("text is required for plan")
        if raw_input:
            raise ValidationError("input must be empty for plan")
        normalized: Row = {}
    elif skill == "calc":
        if not text:
            raise ValidationError("text is required for calc")
        if len(json.dumps(raw_input, ensure_ascii=False).encode("utf-8")) > 4096:
            raise ValidationError("input for calc is too large")
        normalized = dict(raw_input)
    elif skill == "geofence":
        _check_keys(raw_input, {"target", "takeoff_alt_m", "cruise_speed_mps"}, {"zones"}, "input")
        target = _point(raw_input["target"], "input.target")
        alt = _number(raw_input["takeoff_alt_m"], "input.takeoff_alt_m", 0, 500, strict_low=True)
        speed = _number(raw_input["cruise_speed_mps"], "input.cruise_speed_mps", 0, 100, strict_low=True)
        zones = _zones(raw_input.get("zones"))
        normalized = {"target": target, "takeoff_alt_m": alt, "cruise_speed_mps": speed, "zones": zones}
        if not text:
            text = (
                f"Bay tránh {len(zones)} vùng cấm tới ({target['north_m']}, {target['east_m']}) m, "
                f"cao {alt} m, tốc độ {speed} m/s"
            )
    elif skill == "preflight":
        _check_keys(raw_input, {"mission", "conditions"}, {"zones", "vehicle"}, "input")
        mission = _mission(raw_input["mission"], "input.mission")
        conditions = _conditions(raw_input["conditions"])
        zones = _zones(raw_input.get("zones"))
        vehicle = _vehicle(raw_input.get("vehicle"))
        normalized = {"mission": mission, "conditions": conditions, "zones": zones, "vehicle": vehicle}
        if not text:
            text = (
                f"Kiểm tra trước bay ({len(mission['waypoints'])} điểm, "
                f"gió giật {conditions['gust_mps']} m/s, pin {conditions['battery_pct']}%, "
                f"{conditions['sats']} vệ tinh)"
            )
    else:  # diagnose
        _check_keys(raw_input, set(), {"flight_task_id", "telemetry_csv", "mission"}, "input")
        has_flight = "flight_task_id" in raw_input and raw_input["flight_task_id"] is not None
        has_csv = "telemetry_csv" in raw_input and raw_input["telemetry_csv"] is not None
        if has_flight == has_csv:
            raise ValidationError("diagnose requires exactly one of flight_task_id or telemetry_csv")
        if has_flight:
            flight_id = raw_input["flight_task_id"]
            if not isinstance(flight_id, str) or not flight_id.strip() or len(flight_id) > 128:
                raise ValidationError("flight_task_id must be a nonempty string")
            if "mission" in raw_input and raw_input["mission"] is not None:
                raise ValidationError("mission cannot be combined with flight_task_id")
            try:
                csv_text = telemetry_csv_from_flight(control.db, control.cas, flight_id)
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
                raise ValidationError(f"telemetry_csv exceeds {MAX_CSV_BYTES} bytes")
            linked_flight = flight_id
            normalized = {"flight_task_id": flight_id}
            if not text:
                text = f"Chẩn đoán chuyến bay #{flight_id[:7]}"
        else:
            csv_raw = raw_input["telemetry_csv"]
            if not isinstance(csv_raw, str) or not csv_raw.strip():
                raise ValidationError("telemetry_csv must be a nonempty string")
            if len(csv_raw.encode("utf-8")) > MAX_CSV_BYTES:
                raise ValidationError(f"telemetry_csv exceeds {MAX_CSV_BYTES} bytes")
            normalized = {"telemetry_csv": csv_raw}
            if raw_input.get("mission") is not None:
                normalized["mission"] = _mission(raw_input["mission"], "input.mission")
            if not text:
                text = "Chẩn đoán dữ liệu telemetry chuyến bay"

    return skill, text[:MAX_TEXT_LEN], normalized, raw_fly, linked_flight


def _queued_count(db: sqlite3.Connection) -> int:
    return int(db.execute("SELECT count(*) FROM aero_requests WHERE status = 'QUEUED'").fetchone()[0])


def submit_request(
    control: ControlPlane,
    body: dict[str, object],
    *,
    submitted_by: str,
    profile: str | None = None,
) -> dict[str, str | None]:
    """Validate, enforce queue limits, apply plan goal guard, and persist a human request."""
    skill, text, normalized, fly, linked_flight = validate_request(control, body)
    db = control.db
    request_id = "r" + uuid4().hex[:11]
    created_at = _now()
    input_json = json.dumps(normalized, ensure_ascii=False, allow_nan=False)

    if skill == "plan":
        guard = check_goal(text)
        if not guard.ok:
            summary = f"Bị từ chối an toàn: {guard.detail}"
            safety_json = json.dumps({"status": "REJECTED", "detail": guard.detail}, ensure_ascii=False)
            with _transaction(db):
                if _queued_count(db) >= MAX_QUEUED:
                    raise QueueFullError(f"At most {MAX_QUEUED} queued requests are allowed")
                db.execute(
                    """INSERT INTO aero_requests
                       (request_id, skill, text, input_json, fly, status, safety_json, summary,
                        flight_task_id, error, submitted_by, created_at, started_at, finished_at)
                       VALUES (?, ?, ?, ?, ?, 'REJECTED', ?, ?, NULL, ?, ?, ?, ?, ?)""",
                    (request_id, skill, text, input_json, int(fly), safety_json, summary,
                     guard.detail, submitted_by, created_at, created_at, created_at),
                )
                db.execute(
                    "INSERT INTO aero_events (at, level, type, text, ref) VALUES (?, 'warn', 'guard', ?, ?)",
                    (created_at, f"Từ chối #{request_id}: {guard.detail}", request_id),
                )
            return {"request_id": request_id, "flight_task_id": None}

        if fly:
            flight_profile = profile or os.environ.get("AEROFORGE_LEARNER_PROFILE") or "coder_primary"
            safety_json = json.dumps({"status": "N/A", "detail": "Đang chờ bay SITL"}, ensure_ascii=False)
            summary = "Đang chờ bay mô phỏng SITL"

            def on_enqueue(task_id: str) -> None:
                if _queued_count(db) >= MAX_QUEUED:
                    raise QueueFullError(f"At most {MAX_QUEUED} queued requests are allowed")
                db.execute(
                    """INSERT INTO aero_requests
                       (request_id, skill, text, input_json, fly, status, safety_json, summary,
                        flight_task_id, submitted_by, created_at)
                       VALUES (?, ?, ?, ?, 1, 'QUEUED', ?, ?, ?, ?, ?)""",
                    (request_id, skill, text, input_json, safety_json, summary, task_id, submitted_by, created_at),
                )
                db.execute(
                    "INSERT INTO aero_events (at, level, type, text, ref) VALUES (?, 'info', 'request', ?, ?)",
                    (created_at, f"Nhận yêu cầu bay SITL #{request_id}", request_id),
                )

            task_id = control.enqueue_experiment(text, flight_profile, submitted_by, on_enqueue=on_enqueue)
            return {"request_id": request_id, "flight_task_id": task_id}

    safety_json = json.dumps({"status": "N/A", "detail": "Đang chờ xử lý"}, ensure_ascii=False)
    with _transaction(db):
        if _queued_count(db) >= MAX_QUEUED:
            raise QueueFullError(f"At most {MAX_QUEUED} queued requests are allowed")
        db.execute(
            """INSERT INTO aero_requests
               (request_id, skill, text, input_json, fly, status, safety_json, summary,
                flight_task_id, submitted_by, created_at)
               VALUES (?, ?, ?, ?, ?, 'QUEUED', ?, ?, ?, ?, ?)""",
            (request_id, skill, text, input_json, int(fly), safety_json, "Đang chờ trong hàng đợi",
             linked_flight, submitted_by, created_at),
        )
        db.execute(
            "INSERT INTO aero_events (at, level, type, text, ref) VALUES (?, 'info', 'request', ?, ?)",
            (created_at, f"Nhận yêu cầu #{request_id} ({skill})", request_id),
        )
    return {"request_id": request_id, "flight_task_id": linked_flight}


_PUBLIC_COLUMNS = (
    "request_id, skill, text, input_json, status, created_at, started_at, finished_at, "
    "summary, output_json, safety_json, flight_task_id, error"
)


def _format_row(columns: list[str], values: tuple[Any, ...]) -> Row:
    raw = dict(zip(columns, values, strict=True))
    return {
        "request_id": raw["request_id"],
        "skill": raw["skill"],
        "text": raw["text"],
        "input": json.loads(raw["input_json"]),
        "status": raw["status"],
        "created_at": raw["created_at"],
        "started_at": raw["started_at"],
        "finished_at": raw["finished_at"],
        "summary": raw["summary"],
        "output": json.loads(raw["output_json"]) if raw["output_json"] is not None else None,
        "safety": json.loads(raw["safety_json"]) if raw["safety_json"] is not None else None,
        "flight_task_id": raw["flight_task_id"],
        "error": raw["error"],
    }


def list_requests(db: sqlite3.Connection, *, limit: int = 20) -> list[Row]:
    """Return the most recent requests without submitted_by."""
    cursor = db.execute(
        f"SELECT {_PUBLIC_COLUMNS} FROM aero_requests ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (limit,),
    )
    columns = [col[0] for col in cursor.description]
    return [_format_row(columns, row) for row in cursor.fetchall()]


def get_request(db: sqlite3.Connection, request_id: str) -> Row:
    """Return one public request or raise RequestNotFound."""
    cursor = db.execute(
        f"SELECT {_PUBLIC_COLUMNS} FROM aero_requests WHERE request_id = ?",
        (request_id,),
    )
    row = cursor.fetchone()
    if row is None:
        raise RequestNotFound(request_id)
    columns = [col[0] for col in cursor.description]
    return _format_row(columns, row)
