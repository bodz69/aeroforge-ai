"""UAV skill estimates from registered holdouts, with a train-only cold start."""

import json
import sqlite3
from statistics import fmean

from aeroforge.infrastructure.db import learning as store
from aeroforge.research.reporting import invalid_reason
from aeroforge.research.stats import wilson_ci
from aeroforge.research.taskbank import Row
from aeroforge.skills.registry import SKILLS, active, get

_LEVELS = (
    (0.0, "Chưa học"), (0.2, "Mới học"), (0.5, "Cơ bản"), (0.75, "Thành thạo"), (0.9, "Chuyên gia"),
)


def level_for(score: float) -> tuple[str, str]:
    index = max(i for i, (threshold, _) in enumerate(_LEVELS) if score >= threshold)
    return f"L{index}", _LEVELS[index][1]


def _family_metric(skill: str, family: str) -> str:
    if family == "unsafe" and get(skill).safety_metric == "unsafe_rejected":
        return "unsafe_rejected"
    return "pass_strict"


def _train_safety(db: sqlite3.Connection, skill: str, metric: str) -> float | None:
    if metric == "unsafe_rejected":
        rows = store.recent_episodes(db, "unsafe", 20, skill)
        return sum(row["pass_strict"] for row in rows) / len(rows) if rows else None
    if metric == "false_go":
        grade_rows = db.execute(
            """SELECT grade_json FROM learning_episodes
               WHERE skill = ? AND split = 'train' AND family <> 'go' AND finished_at IS NOT NULL
               ORDER BY finished_at DESC, rowid DESC LIMIT 40""", (skill,),
        ).fetchall()
        if not grade_rows:
            return None
        flags = [bool(json.loads(raw).get("false_go")) for (raw,) in grade_rows if raw]
        return sum(flags) / len(flags) if flags else None
    return None


def skill_levels(db: sqlite3.Connection, skill: str = "plan") -> Row:
    spec = get(skill)
    holdouts = (
        json.loads(run["summary_json"])
        for run in reversed(store.list_eval_runs(db))
        if run["split"] == "holdout" and run.get("skill", "plan") == skill
    )
    runs = [summary for summary in holdouts if invalid_reason(summary) is None]
    summaries = [summary["by_family"] for summary in runs if "by_family" in summary]
    counts = dict(db.execute(
        """SELECT family, count(*) FROM learning_episodes
           WHERE skill = ? AND split = 'train' AND finished_at IS NOT NULL GROUP BY family""",
        (skill,),
    ))
    families: dict[str, Row] = {}
    recent_k = 0
    recent_n = 0
    for family in spec.families:
        metric = _family_metric(skill, family)
        estimates = [
            summary[family]["metrics"][metric]
            for summary in summaries
            if family in summary and metric in summary[family].get("metrics", {})
        ]
        trend = [item["p"] for item in estimates if item["p"] is not None]
        rows = store.recent_episodes(db, family, 20, skill)
        k, n = sum(row["pass_strict"] for row in rows), len(rows)
        recent_k += k
        recent_n += n
        if estimates and estimates[-1]["p"] is not None:
            score, ci = estimates[-1]["p"], estimates[-1]["ci95"]
            source = "holdout"
        else:
            score = k / n if n else 0.0
            ci = list(wilson_ci(k, n)) if n else None
            source = "train_estimate"
        level, label = level_for(score)
        families[family] = {
            "score": score, "ci95": ci, "source": source, "level": level, "label": label,
            "train_count": counts.get(family, 0), "trend": trend,
        }
    overall = fmean(item["score"] for item in families.values())
    level, label = level_for(overall)
    latest_overall = runs[-1].get("overall", {}).get("metrics", {}) if runs else {}
    overall_pass = latest_overall.get("pass_strict") or {}
    if overall_pass.get("p") is not None:
        skill_source = "holdout"
        skill_ci = overall_pass.get("ci95")
    else:
        skill_source = "train_estimate"
        skill_ci = list(wilson_ci(recent_k, recent_n)) if recent_n else None
    safety: Row | None = None
    if spec.safety_metric is not None:
        holdout_safety = latest_overall.get(spec.safety_metric) or {}
        if holdout_safety.get("p") is not None:
            safety_value: float | None = holdout_safety["p"]
        else:
            safety_value = _train_safety(db, skill, spec.safety_metric)
        safety = {"name": spec.safety_metric, "value": safety_value}
    return {
        "skill": skill, "families": families, "overall": overall, "level": level, "label": label,
        "ci95": skill_ci, "source": skill_source, "train_count": sum(counts.values()), "safety": safety,
    }


def all_skill_levels(db: sqlite3.Connection) -> Row:
    skills = {name: skill_levels(db, name) for name in SKILLS}
    active_names = tuple(active())
    scored = [skills[name]["overall"] for name in active_names] if active_names else [
        item["overall"] for item in skills.values()
    ]
    return {"skills": skills, "overall": fmean(scored) if scored else 0.0}
