"""Snapshot validated UAV notes and register a planning-only holdout run."""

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


def evaluate(db: sqlite3.Connection, root: Path, repeats: int = 1, profile: str = "coder_primary") -> str:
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

    store.set_status(db, "EVALUATING", ref=exp_id, goal=f"Đánh giá holdout {exp_id}")
    try:
        notes, _ = lessons_block(validated_uav_lessons(db))
        path = directory / "lessons.txt"
        path.write_bytes((notes or "").encode())
        condition = "lessons" if notes else "baseline"
        runner.run(root, exp_id, BANK / "holdout_v1.jsonl", condition, repeats, profile, path if notes else None,
                   on_row=on_row)
        reporting.summarize(root, exp_id)
        summary = json.loads((directory / "summary.json").read_bytes())
        store.register_eval_run(db, exp_id, "holdout", condition, str(root), summary)
        rate = summary["overall"]["metrics"]["pass_strict"]["p"]
        result = f"{rate:.1%}" if rate is not None else "N/A"
        store.append_event(db, "success", "eval", f"Đánh giá holdout {exp_id} · Tỷ lệ đạt {result}", exp_id)
        return exp_id
    finally:
        store.set_status(db, "IDLE")
