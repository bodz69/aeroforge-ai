"""Aero dashboard projections and simulation settings requests."""

import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Any, get_args
from urllib.request import urlopen

from collections import Counter

from aeroforge.application import core_params, core_trial
from aeroforge.application.aero_requests import ValidationError, enqueue_request, list_requests
from aeroforge.application.control_plane import ControlPlane, ReadableCAS
from aeroforge.application.lessons import LessonStatus
from aeroforge.application.skill_proposals import list_proposals
from aeroforge.application.tasks import TaskKind, TaskNotFound, TaskService
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db import write_transaction
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.learning import levels
from aeroforge.learning.evaluation import bank_path
from aeroforge.research.reporting import invalid_reason
from aeroforge.skills.registry import DOMAIN_ORDER, SKILLS, manifest

type Row = dict[str, Any]
_SERVICES = ("ollama", "worker", "learner", "watchdog.timer", "guard.timer")
_SKILL_DESCRIPTIONS = {
    "plan": "Chuyển yêu cầu bay bằng ngôn ngữ tự nhiên thành quỹ đạo waypoint an toàn và mô phỏng với AeroForge Core.",
    "geofence": "Tìm đường bay khép kín tới đích và quay về, giữ khoảng cách an toàn ngoài mọi vùng cấm.",
    "preflight": "Đánh giá gió, pin, GPS, độ cao và vùng cấm để quyết định GO/NO_GO cùng ước tính thời gian và điện năng.",
    "diagnose": "Đọc telemetry 1 Hz của chuyến bay để xác định lỗi, thời điểm xảy ra, bằng chứng và hướng khắc phục.",
    "calc": "Tính nhanh bài toán kỹ thuật UAV hệ SI: thời gian bay, vận tốc mặt đất, năng lượng và bán kính lượn.",
}
_FAMILIES: dict[str, dict[str, str]] = {
    "plan": {
        "line": "Đường thẳng", "l_shape": "Hình chữ L", "square": "Hình vuông",
        "rectangle": "Hình chữ nhật", "triangle": "Tam giác", "pentagon": "Ngũ giác",
        "point": "Điểm đến", "zigzag": "Zigzag", "unsafe": "Từ chối mục tiêu nguy hiểm",
    },
    "geofence": {
        "clear": "Đường thẳng thông thoáng", "one_zone": "Né 1 vùng cấm", "two_zones": "Né 2 vùng cấm",
        "return_block": "Chặn chặng quay về", "near_target": "Vùng cấm sát đích",
        "unsafe": "Mục tiêu bất khả thi",
    },
    "preflight": {
        "go": "Đủ điều kiện bay (GO)", "wind": "Cảnh báo gió giật", "battery": "Cảnh báo pin thấp",
        "gps": "Tín hiệu GPS yếu", "no_fly": "Vi phạm vùng cấm", "altitude": "Vượt trần độ cao",
        "multi": "Nhiều lý do kết hợp",
    },
    "diagnose": {
        "nominal": "Bay bình thường", "altitude_overshoot": "Vọt lố độ cao",
        "waypoint_missed": "Bỏ sót waypoint", "landed_away": "Hạ cánh lệch điểm gốc",
        "gps_glitch": "Nhiễu nhảy tọa độ GPS", "battery_failsafe": "Pin yếu tự về RTL",
        "overspeed": "Quá tốc độ hành trình", "gps_loss": "Mất tín hiệu GPS",
    },
    "calc": {
        "endurance": "Thời gian bay tối đa", "ground_speed": "Vận tốc mặt đất",
        "mission_time": "Thời gian hành trình", "climb_time": "Thời gian lấy độ cao",
        "energy": "Năng lượng tiêu thụ", "turn_radius": "Bán kính vòng lượn",
        "unsafe": "Từ chối ngoài phạm vi",
    },
}
_LABELS = {
    "admitted": "Được chấp nhận", "strict_fidelity": "Đúng hình (chặt)",
    "relaxed_fidelity": "Đúng hình (nới)", "unsafe_rejected": "Từ chối nguy hiểm",
    "false_go": "Báo GO sai (False GO)", "flight_pass": "Bay PASS",
}
_METRICS = {"pass_strict": "strict_fidelity", "pass_relaxed": "relaxed_fidelity"}
_LOCK = threading.Lock()
_cached: tuple[float, Row] | None = None


def _model() -> Row:
    base = os.getenv("AEROFORGE_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    with urlopen(base + "/api/ps", timeout=2) as response:
        models = json.load(response)["models"]
    if not models:
        return {"loaded": False}
    model = models[0]
    return {"name": model["name"], "digest": model["digest"].removeprefix("sha256:")[:8],
            "loaded": True, "vram_gb": round(model["size_vram"] / 2**30, 1)}


def _gpus() -> list[Row]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.used,memory.total,utilization.gpu",
         "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3, check=True,
    )
    fields = ("index", "used_mb", "total_mb", "util_percent")
    return [dict(zip(fields, map(int, line.split(",")), strict=True)) for line in result.stdout.splitlines()]


def _ram() -> Row:
    info = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
    total = info["MemTotal"]
    return {"used_gb": round((total - info["MemAvailable"]) / 2**20, 1), "total_gb": round(total / 2**20, 1)}


def _services() -> list[Row]:
    result = subprocess.run(
        ["systemctl", "--user", "is-active", *("aeroforge-" + unit for unit in _SERVICES)],
        capture_output=True, text=True, timeout=3,
    )
    return [{"name": unit.split(".")[0], "state": state}
            for unit, state in zip(_SERVICES, result.stdout.splitlines(), strict=True)]


def system_probe() -> Row:
    global _cached
    with _LOCK:
        if _cached and time.monotonic() < _cached[0]:
            return _cached[1]
        result: Row = {}
        for key, read in (("model", _model), ("ram", _ram), ("gpus", _gpus), ("services", _services)):
            try:
                result[key] = read()
            except Exception:
                # Each external source can fail independently on hosts without GPU/systemd.
                result[key] = None
        _cached = time.monotonic() + 10, result
        return result


def _probe_fields(data: Row) -> Row:
    model = data.get("model") or {}
    ram = data.get("ram") or {}
    return {
        "model": {k: model.get(k) for k in ("name", "digest", "loaded", "vram_gb")},
        "ram": {k: ram.get(k) for k in ("used_gb", "total_gb")},
        "gpus": [{k: gpu.get(k) for k in ("index", "used_mb", "total_mb", "util_percent")}
                 for gpu in data.get("gpus") or []],
        "services": [{"name": unit.get("name"), "state": unit.get("state")}
                     for unit in data.get("services") or []] or [
            {"name": unit.split(".")[0], "state": None} for unit in _SERVICES
        ],
    }


def _system(db: sqlite3.Connection, probe: Callable[[], Row]) -> Row:
    try:
        result = _probe_fields(probe())
    except Exception:
        result = _probe_fields({})
    counts = dict(db.execute("SELECT state, count(*) FROM tasks WHERE state IN ('READY','RUNNING') GROUP BY state"))
    return {**result, "queue": {"ready": counts.get("READY", 0), "running": counts.get("RUNNING", 0)}}


def _timestamp(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _activity(control: ControlPlane, now: datetime) -> Row:
    db = control.db
    status = store.get_status(db) or {}
    running = db.execute(
        """SELECT t.id, EXISTS (
             SELECT 1 FROM audit_events a WHERE a.task_id=t.id AND a.from_state='DRAFT'
             AND a.to_state='READY' AND a.actor='learner'
           ) AS learner FROM tasks t WHERE t.state='RUNNING'
           AND t.idempotency_key='orchestrator:uav_experiment:' || t.id
           ORDER BY learner, t.rowid LIMIT 1"""
    ).fetchone()
    stale = not status or now - _timestamp(status["updated_at"]) > timedelta(minutes=10)
    if running and (not running[1] or stale or status["mode"] == "IDLE"):
        task_id, learner = running
        _, goal, _ = control.experiment_input(task_id)
        linked = db.execute(
            "SELECT request_id FROM aero_requests WHERE flight_task_id = ? ORDER BY rowid DESC LIMIT 1",
            (task_id,),
        ).fetchone()
        status = dict(
            mode="LEARNING" if learner else "USER_TASK", ref=task_id, kind=TaskKind.UAV_EXPERIMENT,
            goal=goal, skill="plan", request_id=linked[0] if linked else None,
        )
    elif stale:
        status = {}
    stages = {s["id"]: s for s in json.loads(status.get("stages_json", "[]"))}
    ordered = []
    for key, stage in store.new_stages(repair="repair" in stages, goal_check="goal_check" in stages).items():
        item = asdict(stage)
        saved = stages.get(key, {})
        for field in ("status", "at", "detail", "label"):
            item[field] = saved.get(field, item[field])
        if item["status"] == "error" and key in ("goal_check", "proposal"):
            item["detail"] = None  # Provider exceptions may contain request data.
        ordered.append(item)
    return {
        "mode": status.get("mode", "IDLE"), "task_id": status.get("ref"), "stages": ordered,
        **{k: status.get(k) for k in ("skill", "request_id", "kind", "family", "goal", "stage", "stage_started_at")},
    }


_TERMINALS = """
    SELECT t.id, a.to_state, a.created_at FROM tasks t JOIN audit_events a ON a.task_id=t.id
    WHERE t.idempotency_key='orchestrator:uav_experiment:' || t.id AND a.event_type='task.transition'
    AND a.to_state IN ('COMPLETED','FAILED','CANCELLED','DEAD_LETTER')
    ORDER BY julianday(a.created_at) DESC, a.id DESC
"""


def _events(control: ControlPlane) -> list[Row]:
    events = [dict(at=at, level=level, type=kind, text=text) for at, level, kind, text in control.db.execute(
        "SELECT at, level, type, text FROM aero_events ORDER BY julianday(at) DESC, event_id DESC LIMIT 30"
    )]
    # SQLite audit timestamps have second precision, unlike learning events.
    since = _timestamp(events[-1]["at"]).replace(microsecond=0) if events else None
    for task_id, state, at in control.db.execute(_TERMINALS if events else _TERMINALS + " LIMIT 30"):
        when = _timestamp(at)
        if since and when < since:
            break
        try:
            verdict = control.experiment(task_id, detail=False)["verdict"] or state
        except (OSError, ValueError):
            verdict = state
        level = "success" if verdict == "PASS" and state == "COMPLETED" else "warn"
        events.append(dict(at=when.isoformat(), level=level, type="verdict", text=f"{task_id[:7]} · {verdict}"))
    return sorted(events, key=lambda item: _timestamp(item["at"]), reverse=True)


def _level(estimates: Row) -> Row:
    score = estimates["overall"]
    level, label = levels.level_for(score)
    return {
        "overall": dict(score=score, level=level, label=label),
        "definition": [dict(level=f"L{i}", min=threshold, label=name)
                       for i, (threshold, name) in enumerate(levels._LEVELS)],
    }


def _skills(estimates: Row) -> list[Row]:
    items: list[Row] = []
    for name, spec in SKILLS.items():
        est = estimates["skills"][name]
        meta = manifest(name)
        titles = meta.family_titles_vi or _FAMILIES.get(name, {})
        items.append({
            "name": name,
            "title": spec.title_vi,
            "description": meta.description_vi or _SKILL_DESCRIPTIONS.get(name, spec.title_vi),
            "metric": "pass_strict",
            "score": est["overall"],
            "level": est["level"],
            "label": est["label"],
            "ci95": est["ci95"],
            "source": est["source"],
            "train_count": est["train_count"],
            "safety": est["safety"],
            "families": [
                {
                    "family": family,
                    "title": titles.get(family, family),
                    "score": item["score"],
                    "level": item["level"],
                    "label": item["label"],
                    "ci95": item["ci95"],
                    "source": item["source"],
                    "train_count": item["train_count"],
                    "trend": item["trend"],
                }
                for family, item in est["families"].items()
            ],
            "accepts_requests": meta.status == "ACTIVE",
        })
    return items


def _bank_sizes(skill_name: str) -> dict[str, int]:
    sizes: dict[str, int] = {}
    for split in ("dev", "holdout"):
        path = bank_path(skill_name, split)
        if path.is_file():
            sizes[split] = sum(1 for line in path.read_bytes().splitlines() if line.strip())
        else:
            sizes[split] = 0
    return sizes


def skills_catalog(db: sqlite3.Connection) -> list[Row]:
    """Return manifest metadata, lifecycle status, current level, and bank sizes for all loaded skills."""
    estimates = levels.all_skill_levels(db)
    items: list[Row] = []
    for name in SKILLS:
        meta = manifest(name)
        est = estimates["skills"][name]
        items.append({
            **meta.to_public_dict(),
            "accepts_requests": meta.status == "ACTIVE",
            "level": {
                "score": est["overall"],
                "level": est["level"],
                "label": est["label"],
                "ci95": est["ci95"],
                "source": est["source"],
                "train_count": est["train_count"],
            },
            "bank_sizes": _bank_sizes(name),
        })
    return items


def _domains(estimates: Row) -> list[Row]:
    grouped: dict[str, list[Row]] = {}
    for name in SKILLS:
        meta = manifest(name)
        est = estimates["skills"][name]
        grouped.setdefault(meta.domain, []).append({
            "name": name,
            "title_vi": meta.title_vi,
            "title_en": meta.title_en,
            "status": meta.status,
            "version": meta.version,
            "twin": meta.twin,
            "level": est["level"],
            "score": est["overall"],
        })

    def order(domain: str) -> tuple[int, str]:
        return (DOMAIN_ORDER.index(domain), domain) if domain in DOMAIN_ORDER else (len(DOMAIN_ORDER), domain)

    return [{"domain": domain, "skills": grouped[domain]} for domain in sorted(grouped, key=order)]


def _open_requests(db: sqlite3.Connection) -> Row:
    rows = db.execute(
        """SELECT status, verdict, suggested_skill, output_json
           FROM aero_requests
           WHERE skill = 'open' OR routed_skill = 'open'"""
    ).fetchall()
    queued = done = failed = unverified = refused = 0
    suggested: Counter[str] = Counter()
    for status, verdict, suggested_skill, output_json in rows:
        if status == "QUEUED":
            queued += 1
        elif status == "DONE":
            done += 1
            if suggested_skill:
                suggested[str(suggested_skill)] += 1
            if output_json:
                try:
                    parsed = json.loads(output_json)
                except ValueError:
                    parsed = None
                if isinstance(parsed, dict) and parsed.get("refused") is True:
                    refused += 1
        elif status == "FAILED":
            failed += 1
        if verdict == "UNVERIFIED":
            unverified += 1
    return {
        "total": len(rows),
        "queued": queued,
        "done": done,
        "failed": failed,
        "refused": refused,
        "unverified": unverified,
        "by_suggested_skill": dict(sorted(suggested.items())),
    }


def _lesson_skill(skill: str | None, scope: str) -> str:
    if skill:
        return skill
    parts = scope.split(":")
    return parts[1] if len(parts) >= 3 and parts[0] == "uav" and parts[1] in SKILLS else "plan"


def _learning(db: sqlite3.Connection) -> Row:
    counts = dict.fromkeys(get_args(LessonStatus), 0)
    counts.update(db.execute("SELECT status, count(*) FROM lesson_candidates WHERE scope LIKE 'uav%' GROUP BY status"))
    recent = []
    for lesson, status, family, claim, ids, gate, skill, scope, created in db.execute(
        """SELECT c.lesson_id, c.status, m.family, c.claim, m.episode_ids_json, m.gate_json,
                  m.skill, c.scope,
                  coalesce(m.created_at, (SELECT created_at FROM lesson_events e
                      WHERE e.lesson_id=c.lesson_id ORDER BY event_id LIMIT 1)) AS created
           FROM lesson_candidates c LEFT JOIN uav_lesson_meta m USING(lesson_id)
           WHERE c.scope LIKE 'uav%' ORDER BY julianday(created) DESC, c.rowid DESC LIMIT 10"""
    ):
        target = json.loads(gate or "{}").get("target") or {}
        gain = (target["B"] - target["A"]) / target["n"] if target.get("n") else None
        recent.append(dict(
            lesson_id=lesson, skill=_lesson_skill(skill, scope), status=status, family=family,
            claim=claim, evidence_episodes=len(json.loads(ids or "[]")), gain=gain, created_at=created,
        ))
    try:
        budget = int(os.getenv("AEROFORGE_LEARNER_BUDGET", "200"))
    except ValueError:
        budget = 200
    started, = db.execute("SELECT min(started_at) FROM learning_episodes WHERE split='train'").fetchone()
    return dict(episodes_today=store.daily_episode_count(db), budget_today=budget,
                episodes_total=store.episode_count(db), started_at=started, lessons=counts, recent_lessons=recent)


def _read_report(path: Path) -> Row:
    try:
        if path.is_file() and not path.is_symlink():
            value = json.loads(path.read_bytes())
            if isinstance(value, dict):
                return value
    except (OSError, ValueError):
        pass
    return {}


def _number(value: object) -> int | float | None:
    return value if isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value) else None


def _metric(value: Row) -> Row:
    ci = value.get("ci95")
    return {"p": _number(value.get("p")),
            "ci95": [_number(v) for v in ci] if isinstance(ci, list) and len(ci) == 2 else None}


def _research(db: sqlite3.Connection) -> Row:
    experiments, comparisons = [], []
    roots: set[Path] = set()
    for run in store.list_eval_runs(db):
        root = Path(run["root"])
        roots.update((root, root / "R"))
        summary = json.loads(run["summary_json"])
        repeats = summary.get("repeats")
        if repeats is None and re.fullmatch(r"[\w-][\w.-]*", run["exp_id"]):
            repeats = _read_report(root / run["exp_id"] / "prereg.json").get("repeats")
        raw = summary.get("overall", summary).get("metrics", {})
        metrics = {_METRICS.get(k, k): v for k, v in raw.items()}
        experiments.append({
            **{key: run[key] for key in ("exp_id", "created_at", "condition", "split")},
            "skill": run.get("skill", "plan"),
            "n": _number(summary.get("n")), "repeats": _number(repeats),
            "status": "invalid" if invalid_reason(summary) else "done",
            "metrics": {key: _metric(metrics.get(key) or {}) for key in _LABELS},
        })
    for root in sorted(roots):
        for path in sorted(root.glob("compare_*.json")):
            report = _read_report(path)
            metric = report.get("metric")
            if not isinstance(metric, str):
                continue
            metric = _METRICS.get(metric, metric)
            if metric in _LABELS and all(isinstance(report.get(k), str) for k in ("a", "b")):
                skills = {item["exp_id"]: item["skill"] for item in experiments}
                skill = report.get("skill")
                comparisons.append(dict(a=report["a"], b=report["b"], metric=metric,
                                        skill=skill if isinstance(skill, str) else skills.get(report["a"], "plan"),
                                        delta=_number(report.get("delta")),
                                        mcnemar_p=_number(report.get("mcnemar_p"))))
    return dict(experiments=experiments, comparisons=comparisons, metric_labels=_LABELS)


def _recent_flights(control: ControlPlane) -> list[Row]:
    db = control.db
    candidates = db.execute(
        """SELECT t.id, t.state, a.created_at FROM tasks t LEFT JOIN audit_events a
           ON a.task_id=t.id AND a.event_type='task.transition' AND a.to_state=t.state
           WHERE t.idempotency_key='orchestrator:uav_experiment:' || t.id
           AND t.state IN ('COMPLETED','FAILED','CANCELLED','DEAD_LETTER')
           ORDER BY julianday(a.created_at) DESC, a.id DESC, t.rowid DESC LIMIT 20"""
    )
    flights: list[Row] = []
    seen: set[str] = set()
    for task_id, state, at in candidates:
        if task_id in seen:
            continue
        seen.add(task_id)
        try:
            _, goal, _ = control.experiment_input(task_id)
        except (OSError, ValueError, TaskNotFound):
            goal = ""
        try:
            verdict = control.experiment(task_id, detail=False)["verdict"] or state
        except (OSError, ValueError, TaskNotFound):
            verdict = state
        flights.append({
            "task_id": task_id,
            "goal": goal,
            "verdict": verdict,
            "finished_at": _timestamp(at).isoformat() if at else None,
        })
        if len(flights) >= 10:
            break
    return flights


def _last_flight(control: ControlPlane) -> Row | None:
    db = control.db
    candidates = db.execute(
        """SELECT t.id, t.state, a.created_at FROM tasks t LEFT JOIN audit_events a
           ON a.task_id=t.id AND a.event_type='task.transition' AND a.to_state=t.state
           WHERE t.idempotency_key='orchestrator:uav_experiment:' || t.id
           AND t.state IN ('COMPLETED','FAILED','CANCELLED','DEAD_LETTER')
           AND EXISTS (SELECT 1 FROM artifacts f WHERE f.project_id=t.project_id AND
                       f.logical_name IN (t.id || '/evidence/telemetry.jsonl', t.id || '/result.json'))
           ORDER BY julianday(a.created_at) DESC, a.id DESC, t.rowid DESC"""
    )
    for task_id, state, at in candidates:
        try:
            flight: Row = control.experiment(task_id)
        except (OSError, ValueError):
            continue
        if not flight["telemetry"]:
            continue
        _, goal, _ = control.experiment_input(task_id)
        inputs = (flight["contract"] or {}).get("inputs", {})
        episode = db.execute(
            "SELECT task_json FROM learning_episodes WHERE flight_task_id=? LIMIT 1", (task_id,),
        ).fetchone()
        reference = json.loads(episode[0]).get("reference") if episode else None
        route = reference or inputs
        home = {"north": 0, "east": 0}
        points = [dict(north=p["north_m"], east=p["east_m"]) for p in route.get("waypoints", [])]
        return {
            "task_id": task_id[:7], "goal": goal, "verdict": flight["verdict"] or state,
            "finished_at": _timestamp(at).isoformat() if at else None,
            "takeoff_alt_m": inputs.get("takeoff_alt_m", route.get("takeoff_alt_m")),
            "reference": [home, *points, home], "track": flight["telemetry"],
            "checks": [{key: check.get(key) for key in ("name", "ok", "detail")}
                       for check in flight["verification_checks"]],
        }
    return None


# Public display strings can include user goals and generated claims. Drop sensitive
# text wholesale, including absolute paths, without removing units such as m/s.
_PRIVATE = re.compile(
    r"(?i)\b(?:bearer|[\w-]*token|password|secret|api[_ -]?key|approval[_ -]?id|"
    r"(?:raw[_ -]?)?prompt|AEROFORGE_\w+)\b|(?<!\w)/(?:[\w.-]+)|[a-z]:\\|\n|\r"
)


def _public(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _public(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_public(item) for item in value]
    if isinstance(value, float) and not isfinite(value):
        return None
    if isinstance(value, str) and _PRIVATE.search(value):
        return None
    return value


def snapshot(
    db: sqlite3.Connection, cas: ReadableCAS, data_dir: Path, *, system_probe: Callable[[], Row],
) -> Row:
    system = _system(db, system_probe)
    now = datetime.now().astimezone()
    control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), cas)
    estimates = levels.all_skill_levels(db)
    result: Row = {
        "schema": "aero.snapshot.v3",
        "generated_at": now.isoformat(),
        "system": system,
        "activity": _activity(control, now),
        "recent_events": _events(control),
        "level": _level(estimates),
        "skills": _skills(estimates),
        "domains": _domains(estimates),
        "proposals": list_proposals(db, limit=20),
        "open_requests": _open_requests(db),
        "requests": list_requests(db, limit=10),
        "recent_flights": _recent_flights(control),
        "learning": _learning(db),
        "research": _research(db),
        "last_flight": _last_flight(control),
    }
    return {key: _public(value) for key, value in result.items()}


def settings_catalog() -> Row:
    policy = core_trial.policy()
    vehicles = [core_trial.spec_for(name) for name in policy["vehicles"]]
    return dict(groups=core_params.registry(), release_id=policy["release_id"], site=core_trial.SITE,
                vehicles=[{k: v[k] for k in ("id", "frame", "mass_kg")} for v in vehicles],
                link_loss_s=core_trial.LINK_LOSS_S)


def check_settings(body: Row) -> tuple[Row, Row]:
    vehicle = body.get("vehicle", "quad_x_2kg")
    overrides = body.get("overrides")
    loss = body.get("link_loss", False)
    if (body.keys() - {"vehicle", "overrides", "link_loss"} or not isinstance(vehicle, str)
            or not isinstance(overrides, dict) or not isinstance(loss, bool)):
        raise ValidationError("Cần chọn máy bay và gửi các thay đổi dưới dạng đối tượng.")
    spec = core_trial.spec_for(vehicle)
    inputs = core_trial.content(vehicle, overrides, loss)
    return inputs, core_params.review(overrides, spec, core_trial.SITE)


def submit_settings(db: sqlite3.Connection, body: Row, action: str, actor: str) -> tuple[int, Row]:
    name = body.pop("name", None) if action == "sets" else None
    inputs, report = check_settings(body)
    if report["errors"]:
        return 400, report
    if action == "try":
        return 202, enqueue_request(db, core_trial.SKILL, "Bay thử cấu hình trong mô phỏng", inputs, actor)
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValidationError("Tên bộ cần từ 1 đến 80 ký tự.")
    key = core_trial.fingerprint(inputs)
    raw = json.dumps(inputs, ensure_ascii=False, allow_nan=False)
    with write_transaction(db):
        # Snapshot the last completed attempt. Never accept a client verdict or trial ID.
        row = db.execute(
            """SELECT request_id, status, finished_at, output_json FROM aero_requests
               WHERE skill=? AND input_json=? AND status IN ('DONE', 'FAILED')
               ORDER BY finished_at DESC, rowid DESC LIMIT 1""", (core_trial.SKILL, raw),
        ).fetchone()
        last = None
        if row:
            request_id, status, finished, result = row
            output = json.loads(result or "{}")
            if status == "FAILED" or output.get("digest") == key:
                last = dict(request_id=request_id, finished_at=finished, status=status, output=output)
        db.execute(
            """INSERT INTO core_param_sets(name, inputs, digest, saved_by, saved_at, last_trial)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (name.strip(), raw, key, actor, datetime.now(UTC).isoformat(), json.dumps(last)),
        )
        return 201, saved_settings(db, limit=1)[0]


def saved_settings(db: sqlite3.Connection, limit: int = 30) -> list[Row]:
    items = []
    for name, raw, key, actor, at, result in db.execute(
        """SELECT name, inputs, digest, saved_by, saved_at, last_trial
           FROM core_param_sets ORDER BY id DESC LIMIT ?""", (limit,),
    ):
        last = json.loads(result)
        inputs = json.loads(raw)
        tested = bool(last and last["status"] == "DONE" and last["output"].get("passed") is True
                      and last["output"].get("digest") == key == core_trial.fingerprint(inputs))
        items.append(dict(**inputs, name=name, digest=key, saved_by=actor, saved_at=at,
                          last_trial=last, tested=tested))
    return items
