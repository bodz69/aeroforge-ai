"""Snapshot validated UAV notes and register a per-skill holdout run."""

import json
import sqlite3
from datetime import date
from itertools import count
from pathlib import Path

from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.infrastructure.db import learning as store
from aeroforge.learning.progress import Progress, planning_progress
from aeroforge.research import reporting, runner
from aeroforge.research.taskbank import BANK, Row
from aeroforge.skills.registry import SHEET_SKILLS, active, get


def bank_path(skill: str, split: str) -> Path:
    directory = BANK if skill == "plan" else BANK / get(skill).name
    return directory / f"{split}_v1.jsonl"


def next_skill(db: sqlite3.Connection) -> str:
    # Scheduled evaluations use reusable v1 banks. The care gate is single-use.
    skills = tuple(name for name in active() if name not in SHEET_SKILLS)
    last = db.execute(
        "SELECT skill FROM eval_runs WHERE split='holdout' ORDER BY created_at DESC, rowid DESC LIMIT 1"
    ).fetchone()
    if last and last[0] in skills:
        return skills[(skills.index(last[0]) + 1) % len(skills)]
    return skills[0]


def evaluate(
    db: sqlite3.Connection, root: Path, repeats: int = 1, profile: str = "coder_primary", skill: str = "plan",
) -> tuple[str, bool]:
    bank = bank_path(skill, "holdout")
    if repeats < 1:
        raise ValueError("Expected positive repeats")
    prefix = f"H{date.today():%Y%m%d}-"
    root.mkdir(parents=True, exist_ok=True)
    for n in count(1):
        exp_id = f"{prefix}{n}"
        if db.execute("SELECT 1 FROM eval_runs WHERE exp_id = ?", (exp_id,)).fetchone():
            continue
        directory = root / exp_id
        try:
            directory.mkdir()
        except FileExistsError:
            continue
        break

    def on_row(i: int, total: int, task: Row) -> Progress:
        if i == 1:
            store.append_event(db, "info", "eval", f"Bắt đầu đánh giá holdout {exp_id} ({total} bài)", exp_id)
        title = f"Đánh giá holdout {exp_id}: {i}/{total} — {task['family']}"
        return planning_progress(db, "EVALUATING", exp_id, title, task)

    store.set_status(db, "EVALUATING", ref=exp_id, skill=skill, goal=f"Đánh giá holdout {exp_id}")
    try:
        notes, _ = lessons_block(validated_uav_lessons(db, skill))
        path = directory / "lessons.txt"
        path.write_bytes((notes or "").encode())
        condition = "lessons" if notes else "baseline"
        runner.run(root, exp_id, bank, condition, repeats, profile, path if notes else None,
                   skill=skill, answer_format="v1", on_row=on_row)
        reporting.summarize(root, exp_id)
        summary = json.loads((directory / "summary.json").read_bytes())
        store.register_eval_run(db, exp_id, "holdout", condition, str(root), summary, skill)
        reason = reporting.invalid_reason(summary)
        if reason is not None:
            message = f"Đánh giá holdout {exp_id} không hợp lệ: {reason} — không dùng để tính trình độ"
            store.append_event(db, "warn", "eval", message, exp_id)
            return exp_id, False
        rate = summary["overall"]["metrics"]["pass_strict"]["p"]
        result = f"{rate:.1%}" if rate is not None else "N/A"
        store.append_event(db, "success", "eval", f"Đánh giá holdout {exp_id} · Tỷ lệ đạt {result}", exp_id)
        return exp_id, True
    finally:
        store.set_status(db, "IDLE")
