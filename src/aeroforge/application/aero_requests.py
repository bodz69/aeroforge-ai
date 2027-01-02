"""Validation, submission and read queries for human dashboard requests."""

import json
import os
import secrets
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from random import Random
from typing import Any, Literal
from uuid import uuid4

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_schema import validate
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.skills import care
from aeroforge.skills.registry import active, manifest
from aeroforge.skills.telemetry import telemetry_csv_from_flight

type Row = dict[str, Any]
type RequestStatus = Literal["QUEUED", "RUNNING", "DONE", "FAILED", "REJECTED"]
type Normalizer = Callable[[ControlPlane, str, Row], tuple[str, Row, str | None]]

MAX_TEXT_LEN = 1000
MAX_ZONES = 8
MAX_WAYPOINTS = 5
MAX_CSV_BYTES = 64 * 1024
MAX_CALC_INPUT_BYTES = 4096
MAX_OPEN_INPUT_BYTES = 4096
MAX_AUTO_INPUT_BYTES = 64 * 1024
MAX_QUEUED = 5

SPECIAL_SKILLS: tuple[str, ...] = ("auto", "open", "mission")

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


def _json_byte_len(data: Row, label: str, limit: int) -> None:
    try:
        size = len(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"input for {label} must be valid JSON") from exc
    if size > limit:
        raise ValidationError(f"input for {label} is too large")


def _normalize_calc(_control: ControlPlane, text: str, raw_input: Row) -> tuple[str, Row, str | None]:
    _json_byte_len(raw_input, "calc", MAX_CALC_INPUT_BYTES)
    return text, dict(raw_input), None


def _normalize_geofence(_control: ControlPlane, text: str, raw_input: Row) -> tuple[str, Row, str | None]:
    zones = list(raw_input["zones"]) if raw_input.get("zones") is not None else []
    target = raw_input["target"]
    alt = raw_input["takeoff_alt_m"]
    speed = raw_input["cruise_speed_mps"]
    normalized: Row = {
        "target": dict(target),
        "takeoff_alt_m": alt,
        "cruise_speed_mps": speed,
        "zones": [dict(z) for z in zones],
    }
    if not text:
        text = (
            f"Bay tránh {len(zones)} vùng cấm tới ({target['north_m']}, {target['east_m']}) m, "
            f"cao {alt} m, tốc độ {speed} m/s"
        )
    return text, normalized, None


def _normalize_preflight(_control: ControlPlane, text: str, raw_input: Row) -> tuple[str, Row, str | None]:
    mission = dict(raw_input["mission"])
    conditions = dict(raw_input["conditions"])
    zones = [dict(z) for z in raw_input["zones"]] if raw_input.get("zones") is not None else []
    raw_vehicle = raw_input.get("vehicle")
    vehicle = {**_DEFAULT_VEHICLE, **raw_vehicle} if isinstance(raw_vehicle, dict) else dict(_DEFAULT_VEHICLE)
    normalized: Row = {
        "mission": mission,
        "conditions": conditions,
        "zones": zones,
        "vehicle": vehicle,
    }
    if not text:
        text = (
            f"Kiểm tra trước bay ({len(mission['waypoints'])} điểm, "
            f"gió giật {conditions['gust_mps']} m/s, pin {conditions['battery_pct']}%, "
            f"{conditions['sats']} vệ tinh)"
        )
    return text, normalized, None


def _normalize_diagnose(control: ControlPlane, text: str, raw_input: Row) -> tuple[str, Row, str | None]:
    has_flight = raw_input.get("flight_task_id") is not None
    has_csv = raw_input.get("telemetry_csv") is not None
    if has_flight == has_csv:
        raise ValidationError("diagnose requires exactly one of flight_task_id or telemetry_csv")
    if has_flight:
        flight_id = str(raw_input["flight_task_id"])
        if not flight_id.strip():
            raise ValidationError("flight_task_id must be a nonempty string")
        if raw_input.get("mission") is not None:
            raise ValidationError("mission cannot be combined with flight_task_id")
        try:
            csv_text = telemetry_csv_from_flight(control.db, control.cas, flight_id)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
            raise ValidationError(f"telemetry_csv exceeds {MAX_CSV_BYTES} bytes")
        if not text:
            text = f"Chẩn đoán chuyến bay #{flight_id[:7]}"
        return text, {"flight_task_id": flight_id}, flight_id

    csv_raw = str(raw_input["telemetry_csv"])
    if not csv_raw.strip():
        raise ValidationError("telemetry_csv must be a nonempty string")
    if len(csv_raw.encode("utf-8")) > MAX_CSV_BYTES:
        raise ValidationError(f"telemetry_csv exceeds {MAX_CSV_BYTES} bytes")
    normalized: Row = {"telemetry_csv": csv_raw}
    if raw_input.get("mission") is not None:
        normalized["mission"] = dict(raw_input["mission"])
    if not text:
        text = "Chẩn đoán dữ liệu telemetry chuyến bay"
    return text, normalized, None


_NORMALIZERS: dict[str, Normalizer] = {
    "calc": _normalize_calc,
    "geofence": _normalize_geofence,
    "preflight": _normalize_preflight,
    "diagnose": _normalize_diagnose,
}


INCIDENTS = ("LINK_LOSS", "BATTERY_DROP", "GPS_LOSS", "GPS_GLITCH", "NEW_ZONE")


def _mission(inputs: Row) -> Row:
    site = inputs.get("site", {})
    if inputs.keys() - {"site", "practice_incident", "seed"} or not isinstance(site, dict):
        raise ValidationError("Cần kiểm tra lại điều kiện bay.")
    defaults: Row = dict(zones=[], battery_pct=100, wind_mps=0, gust_mps=0, sats=12)
    if site.keys() - defaults.keys():
        raise ValidationError("Có điều kiện bay không được hỗ trợ.")
    values = defaults | site
    if "gust_mps" not in site:
        values["gust_mps"] = values["wind_mps"]
    schema = json.loads(manifest("preflight").input_schema_path().read_bytes())["properties"]
    try:
        validate({k: v for k, v in values.items() if k != "zones"}, schema["conditions"])
        validate(values["zones"], schema["zones"])
    except InvalidStructuredOutput as exc:
        raise ValidationError("Kiểm tra pin, gió, vệ tinh và kích thước vùng cấm.") from exc
    if (values["zones"] is None or type(values["sats"]) is not int or values["battery_pct"] < 30
            or values["gust_mps"] < values["wind_mps"]):
        raise ValidationError("Pin cần ít nhất 30%, gió giật không thấp hơn gió trung bình và số vệ tinh phải nguyên.")
    kind = inputs.get("practice_incident", "none")
    seed = inputs.get("seed", secrets.randbits(32))
    if isinstance(kind, dict):
        if kind.keys() - {"kind", "seed"} or "seed" in inputs:
            raise ValidationError("Cần kiểm tra lại tình huống.")
        seed = kind.get("seed", seed)
        kind = kind.get("kind", "")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValidationError("Số dùng để lặp lại tình huống không hợp lệ.")
    if kind in (None, "none"):
        return dict(site=values)
    if kind == "surprise":
        kind = Random(seed).choice(INCIDENTS)
    if kind not in INCIDENTS:
        raise ValidationError("Tình huống không được hỗ trợ.")
    return dict(site=values, practice_incident=dict(kind=kind, seed=seed))


def validate_request(
    control: ControlPlane, body: dict[str, object],
) -> tuple[str, str, Row, bool, str | None]:
    """Validate and normalize a human request body.

    Returns (skill, text, normalized_input, fly, linked_flight_task_id).
    """
    if body.get("skill") == "mission" and "input" not in body:
        body = dict(body)
        body["input"] = {k: body.pop(k) for k in ("site", "practice_incident", "seed") if k in body}
    extra = body.keys() - {"skill", "text", "input", "fly"}
    if extra:
        raise ValidationError(f"Unexpected request fields: {', '.join(sorted(extra))}")
    active_skills = active()
    allowed_skills = (*active_skills, *SPECIAL_SKILLS)
    skill = body.get("skill")
    if not isinstance(skill, str) or skill not in allowed_skills:
        raise ValidationError(f"skill must be one of: {', '.join(allowed_skills)}")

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

    if skill in SPECIAL_SKILLS:
        if not text:
            raise ValidationError(f"text is required for {skill}")
        limit = MAX_OPEN_INPUT_BYTES if skill == "open" else MAX_AUTO_INPUT_BYTES
        _json_byte_len(raw_input, skill, limit)
        if skill == "mission":
            return skill, text, _mission(raw_input), False, None
        return skill, text[:MAX_TEXT_LEN], dict(raw_input), False, None

    item = manifest(skill)
    try:
        schema = json.loads(item.input_schema_path().read_bytes())
        validate(raw_input, schema, "input")
        if skill in care.NAMES:
            _json_byte_len(raw_input, skill, MAX_CSV_BYTES)
            care.validate_input(skill, raw_input)
    except (OSError, ValueError, InvalidStructuredOutput) as exc:
        raise ValidationError(str(exc)) from exc

    if item.requires_text and not text:
        raise ValidationError(f"text is required for {skill}")

    normalizer = _NORMALIZERS.get(skill)
    if normalizer is not None:
        text, normalized, linked_flight = normalizer(control, text, raw_input)
    else:
        normalized = dict(raw_input)
        linked_flight = None
        if not text:
            text = item.title_vi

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
    if skill == "plan":
        request_id = "r" + uuid4().hex[:11]
        created_at = _now()
        input_json = json.dumps(normalized, ensure_ascii=False, allow_nan=False)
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
            safety_json = json.dumps({"status": "N/A", "detail": "Đang chờ bay AeroForge Core"}, ensure_ascii=False)
            summary = "Đang chờ bay mô phỏng AeroForge Core"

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
                    (created_at, f"Nhận yêu cầu bay AeroForge Core #{request_id}", request_id),
                )

            task_id = control.enqueue_experiment(text, flight_profile, submitted_by, on_enqueue=on_enqueue)
            return {"request_id": request_id, "flight_task_id": task_id}

    return enqueue_request(db, skill, text, normalized, submitted_by, linked_flight)


def enqueue_request(
    db: sqlite3.Connection, skill: str, text: str, inputs: Row, submitted_by: str,
    linked_flight: str | None = None,
) -> dict[str, str | None]:
    """Queue an already validated dashboard request."""
    request_id = "r" + uuid4().hex[:11]
    created_at = _now()
    input_json = json.dumps(inputs, ensure_ascii=False, allow_nan=False)
    safety_json = json.dumps({"status": "N/A", "detail": "Đang chờ xử lý"}, ensure_ascii=False)
    with _transaction(db):
        if _queued_count(db) >= MAX_QUEUED:
            raise QueueFullError(f"At most {MAX_QUEUED} queued requests are allowed")
        db.execute(
            """INSERT INTO aero_requests
               (request_id, skill, text, input_json, fly, status, safety_json, summary,
                flight_task_id, submitted_by, created_at)
               VALUES (?, ?, ?, ?, ?, 'QUEUED', ?, ?, ?, ?, ?)""",
            (request_id, skill, text, input_json, 0, safety_json, "Đang chờ trong hàng đợi",
             linked_flight, submitted_by, created_at),
        )
        db.execute(
            "INSERT INTO aero_events (at, level, type, text, ref) VALUES (?, 'info', 'request', ?, ?)",
            (created_at, f"Nhận yêu cầu #{request_id} ({skill})", request_id),
        )
    return {"request_id": request_id, "flight_task_id": linked_flight}


_PUBLIC_COLUMNS = (
    "request_id, skill, text, input_json, status, created_at, started_at, finished_at, "
    "summary, output_json, safety_json, flight_task_id, error, routed_skill, route_reason, verdict"
)


def _format_row(columns: list[str], values: tuple[Any, ...], *, detail: bool = True) -> Row:
    raw = dict(zip(columns, values, strict=True))
    inputs = json.loads(raw["input_json"])
    include_output = detail or raw["skill"] != "mission"
    output = json.loads(raw["output_json"]) if include_output and raw["output_json"] else None
    if raw["skill"] == "mission":
        inputs = {"site": inputs["site"]}
        if output:
            # Keep full attempts in storage, omit private worksheets and bound public detail.
            for step in output.get("steps", []):
                for key in ("first", "second"):
                    if answer := step.get(key):
                        answer.pop("sheet", None)
                        answer.pop("analysis", None)
                        if len(json.dumps(answer)) > 8000:
                            step[key] = {"truncated": True}
    return {
        "request_id": raw["request_id"],
        "skill": raw["skill"],
        "text": raw["text"],
        "input": inputs,
        "status": raw["status"],
        "created_at": raw["created_at"],
        "started_at": raw["started_at"],
        "finished_at": raw["finished_at"],
        "summary": raw["summary"],
        "output": output,
        "safety": json.loads(raw["safety_json"]) if raw["safety_json"] is not None else None,
        "flight_task_id": raw["flight_task_id"],
        "error": raw["error"],
        "routed_skill": raw["routed_skill"],
        "route_reason": raw["route_reason"],
        "verdict": raw["verdict"],
    }


def list_requests(db: sqlite3.Connection, *, limit: int = 20) -> list[Row]:
    """Return the most recent requests without submitted_by."""
    cursor = db.execute(
        f"SELECT {_PUBLIC_COLUMNS} FROM aero_requests ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (limit,),
    )
    columns = [col[0] for col in cursor.description]
    return [_format_row(columns, row, detail=False) for row in cursor.fetchall()]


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


def recent_missions(db: sqlite3.Connection) -> list[Row]:
    cursor = db.execute(
        """SELECT request_id, text, status, summary, created_at FROM aero_requests
           WHERE skill = 'mission' ORDER BY created_at DESC, rowid DESC LIMIT 10"""
    )
    return [dict(zip((c[0] for c in cursor.description), row, strict=True)) for row in cursor]
