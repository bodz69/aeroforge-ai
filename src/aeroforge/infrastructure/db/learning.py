"""SQLite storage for UAV practice, progress and evaluation runs."""

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal

type Mode = Literal["IDLE", "LEARNING", "USER_TASK", "EVALUATING"]
type Level = Literal["info", "success", "warn", "error"]
type Row = dict[str, Any]


def now() -> str:
    return datetime.now(UTC).isoformat()


def insert_episode(db: sqlite3.Connection, episode_id: str, task: Row, lessons_digest: str | None) -> None:
    db.execute(
        """INSERT INTO learning_episodes
           (episode_id, started_at, family, split, lang, task_json, lessons_digest, tier, skill)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'A', ?)""",
        (episode_id, now(), task["family"], task["split"], task["lang"], json.dumps(task), lessons_digest,
         task.get("skill", "plan")),
    )


def finish_episode(
    db: sqlite3.Connection, episode_id: str, outcome: Row, grade: Row, flight_task_id: str | None = None,
) -> None:
    db.execute(
        """UPDATE learning_episodes SET finished_at = ?, outcome_json = ?, grade_json = ?,
           pass_strict = ?, pass_relaxed = ?, error_labels_json = ?, model_revision = ?,
           tier = ?, flight_task_id = ? WHERE episode_id = ?""",
        (now(), json.dumps(outcome), json.dumps(grade), grade["pass_strict"], grade["pass_relaxed"],
         json.dumps(grade["errors"]), outcome.get("model_revision"), "B" if flight_task_id else "A",
         flight_task_id, episode_id),
    )


def pending_flights(db: sqlite3.Connection) -> list[tuple[str, str]]:
    return db.execute(
        """SELECT episode_id, flight_task_id FROM learning_episodes
           WHERE flight_task_id IS NOT NULL AND flight_verdict IS NULL"""
    ).fetchall()


def set_flight_verdict(db: sqlite3.Connection, episode_id: str, verdict: str) -> bool:
    return db.execute(
        "UPDATE learning_episodes SET flight_verdict = ? WHERE episode_id = ? AND flight_verdict IS NULL",
        (verdict, episode_id),
    ).rowcount == 1


def append_event(
    db: sqlite3.Connection, level: Level, event_type: str, text: str, ref: str | None = None,
) -> None:
    db.execute(
        "INSERT INTO aero_events (at, level, type, text, ref) VALUES (?, ?, ?, ?, ?)",
        (now(), level, event_type, text, ref),
    )


@dataclass
class Stage:
    id: str
    label: str
    status: str = "pending"
    at: str | None = None
    detail: str | None = None


def new_stages(*, repair: bool = False, goal_check: bool = False) -> dict[str, Stage]:
    labels = {
        "goal": "Mục tiêu", "guard": "Kiểm tra mục tiêu",
        **({"goal_check": "Kiểm tra yêu cầu"} if goal_check else {}),
        "proposal": "Đề xuất",
        **({"repair": "Sửa câu trả lời"} if repair else {}),
        "admission": "Xét duyệt", "flight": "Bay mô phỏng", "verify": "Xác minh",
        "grade": "Chấm điểm", "lesson": "Bài học",
    }
    return {key: Stage(key, label) for key, label in labels.items()}


def set_status(
    db: sqlite3.Connection, mode: Mode, *, ref: str | None = None, kind: str | None = None,
    family: str | None = None, goal: str | None = None, stage: str | None = None,
    stages: dict[str, Stage] | None = None, skill: str | None = None, request_id: str | None = None,
) -> None:
    stages = stages or new_stages()
    if stage and stages[stage].status == "pending":
        stages[stage].status = "active"
        stages[stage].at = now()
    started = stages[stage].at if stage else None
    payload = json.dumps([asdict(item) for item in stages.values()], ensure_ascii=False)
    db.execute(
        """INSERT INTO aero_status
           (id, mode, ref, kind, family, goal, stage, stage_started_at, stages_json, updated_at, skill, request_id)
           VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET mode = excluded.mode, ref = excluded.ref, kind = excluded.kind,
           family = excluded.family, goal = excluded.goal, stage = excluded.stage,
           stage_started_at = excluded.stage_started_at, stages_json = excluded.stages_json,
           updated_at = excluded.updated_at, skill = excluded.skill, request_id = excluded.request_id""",
        (mode, ref, kind, family, goal, stage, started, payload, now(),
         skill or ("plan" if mode != "IDLE" else None), request_id),
    )


def _rows(cursor: sqlite3.Cursor) -> list[Row]:
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor]


def get_status(db: sqlite3.Connection) -> Row | None:
    rows = _rows(db.execute("SELECT * FROM aero_status WHERE id = 1"))
    return rows[0] if rows else None


def recent_episodes(db: sqlite3.Connection, family: str, limit: int = 20, skill: str = "plan") -> list[Row]:
    """Return the most recent completed train episodes in chronological order."""
    rows = _rows(db.execute(
        """SELECT * FROM learning_episodes
           WHERE skill = ? AND family = ? AND split = 'train' AND finished_at IS NOT NULL
           ORDER BY finished_at DESC, rowid DESC LIMIT ?""", (skill, family, limit),
    ))
    rows.reverse()
    return rows


def episode_count(db: sqlite3.Connection, skill: str | None = None) -> int:
    if skill is not None:
        return int(db.execute(
            "SELECT count(*) FROM learning_episodes WHERE split = 'train' AND skill = ?", (skill,),
        ).fetchone()[0])
    return int(db.execute("SELECT count(*) FROM learning_episodes WHERE split = 'train'").fetchone()[0])


def daily_episode_count(db: sqlite3.Connection) -> int:
    """Practice episodes today. Model outages (model_error) do not consume the daily budget."""
    return int(db.execute(
        """SELECT count(*) FROM learning_episodes WHERE split = 'train'
           AND date(started_at, 'localtime') = date('now', 'localtime')
           AND coalesce(error_labels_json, '[]') NOT LIKE '%"model_error"%'"""
    ).fetchone()[0])


def register_eval_run(
    db: sqlite3.Connection, exp_id: str, split: str, condition: str, root: str, summary: Row, skill: str = "plan",
) -> None:
    db.execute(
        """INSERT INTO eval_runs (exp_id, split, condition, root, summary_json, created_at, skill)
           VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(exp_id) DO UPDATE SET
           split = excluded.split, condition = excluded.condition, root = excluded.root,
           summary_json = excluded.summary_json, skill = excluded.skill""",
        (exp_id, split, condition, root, json.dumps(summary), now(), skill),
    )


def list_eval_runs(db: sqlite3.Connection) -> list[Row]:
    return _rows(db.execute("SELECT * FROM eval_runs ORDER BY created_at DESC, rowid DESC"))
