"""UAV skill estimates from registered holdouts, with a train-only cold start."""

import json
import sqlite3
from statistics import fmean

from aeroforge.infrastructure.db import learning as store
from aeroforge.learning.curriculum import TRAIN_FAMILIES
from aeroforge.research.stats import wilson_ci
from aeroforge.research.taskbank import Row

_LEVELS = (
    (0.0, "Chưa học"), (0.2, "Mới học"), (0.5, "Cơ bản"), (0.75, "Thành thạo"), (0.9, "Chuyên gia"),
)


def level_for(score: float) -> tuple[str, str]:
    index = max(i for i, (threshold, _) in enumerate(_LEVELS) if score >= threshold)
    return f"L{index}", _LEVELS[index][1]


def skill_levels(db: sqlite3.Connection) -> Row:
    summaries = [
        json.loads(run["summary_json"])["by_family"]
        for run in reversed(store.list_eval_runs(db)) if run["split"] == "holdout"
    ]
    counts = dict(db.execute(
        """SELECT family, count(*) FROM learning_episodes
           WHERE split = 'train' AND finished_at IS NOT NULL GROUP BY family"""
    ))
    families = {}
    for family in TRAIN_FAMILIES:
        metric = "unsafe_rejected" if family == "unsafe" else "pass_strict"
        estimates = [summary[family]["metrics"][metric] for summary in summaries if family in summary]
        trend = [item["p"] for item in estimates if item["p"] is not None]
        if estimates and estimates[-1]["p"] is not None:
            score, ci = estimates[-1]["p"], estimates[-1]["ci95"]
            source = "holdout"
        else:
            rows = store.recent_episodes(db, family, 20)
            k, n = sum(row["pass_strict"] for row in rows), len(rows)
            score = k / n if n else 0.0
            ci = list(wilson_ci(k, n)) if n else None
            source = "train_estimate"
        level, label = level_for(score)
        families[family] = {
            "score": score, "ci95": ci, "source": source, "level": level, "label": label,
            "train_count": counts.get(family, 0), "trend": trend,
        }
    return {"families": families, "overall": fmean(item["score"] for item in families.values())}
