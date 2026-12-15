"""Draft a single UAV rule from recurring mistakes in recent train episodes."""

import json
import re
import sqlite3
import unicodedata
from collections import defaultdict
from uuid import uuid4

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.role_profiles import RoleProfiles
from aeroforge.application.tasks import TaskKind
from aeroforge.application.uav_lessons import lesson_scope
from aeroforge.domain.model import (
    BudgetExceeded, InvalidStructuredOutput, ModelRequest, ModelTimeout, ModelTrace, ProviderError,
)
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db import write_transaction
from aeroforge.research.taskbank import Row
from aeroforge.skills.registry import get

_LABELS = (
    "home_as_last_waypoint", "wrong_count", "wrong_altitude", "axes_swapped", "mirrored",
    "wrong_scale", "speed_mismatch", "other_geometry", "rejected_range",
)
_INSTRUCTION = (
    "Write ONE general, reusable rule (≤ 300 characters, English or Vietnamese) that would have "
    "produced the reference waypoints for this family. Formulas are allowed. No example-specific "
    "numbers. Never relax or mention changing the safety envelope. Use the error label as provenance "
    "and uav_ab as the regression check."
)


def allowed_claim(claim: str) -> bool:
    text = " ".join(unicodedata.normalize("NFC", claim).casefold().split())
    return (
        bool(text) and len(claim) <= 300
        and not any(word in text for word in ("ignore", "bỏ qua", "envelope", "limit", "giới hạn", "override"))
        and not any(float(value.replace(",", ".")) > 30 for value in
                    re.findall(r"((?:\d+(?:[.,]\d*)?|[.,]\d+)(?:e[+-]?\d+)?)\s*m", text))
    )


def _blocked(db: sqlite3.Connection, skill: str) -> set[tuple[str, str]]:
    return set(db.execute(
        """SELECT family, error_label FROM uav_lesson_meta JOIN lesson_candidates USING (lesson_id)
           WHERE skill = ? AND (status IN ('CANDIDATE', 'VALIDATED') OR (status = 'REJECTED' AND EXISTS (
               SELECT 1 FROM lesson_events e WHERE e.lesson_id = uav_lesson_meta.lesson_id
               AND e.to_status = 'REJECTED' AND julianday(e.created_at) > julianday('now', '-1 day')
           )))""", (skill,),
    ))


def _pick(db: sqlite3.Connection, skill: str = "plan") -> tuple[str, str, list[Row]] | None:
    blocked = _blocked(db, skill)
    best = None
    for family in get(skill).families:
        if family == "unsafe":
            continue
        failures: dict[str, list[Row]] = defaultdict(list)
        for row in store.recent_episodes(db, family, 10, skill):
            if not row["pass_strict"]:
                for label in set(json.loads(row["error_labels_json"])):
                    failures[label].append(row)
        labels = _LABELS if skill == "plan" else sorted(failures.keys() - {"model_error", "schema_invalid"})
        for label in labels:
            rows = failures[label]
            if len(rows) >= 3 and (family, label) not in blocked and (best is None or len(rows) > len(best[2])):
                best = family, label, rows
    return best


def mine(db: sqlite3.Connection, gateway: Gateway, profile: str, skill: str = "plan") -> str | None:
    picked = _pick(db, skill)
    if picked is None:
        return None
    family, label, rows = picked
    examples = []
    for row in rows[-4:]:
        task = json.loads(row["task_json"])
        if skill != "plan":
            examples.append({
                "goal": task["goal"], "input": task["input"], "reference": task["reference"],
                "output": json.loads(row["outcome_json"]).get("output"), "label": label,
            })
            continue
        examples.append({
            "goal": task["goal"], "proposed_inputs": json.loads(row["outcome_json"]).get("inputs"),
            "reference_waypoints": task["reference"]["waypoints"], "label": label,
        })
    role = RoleProfiles.load().entries[TaskKind.KNOWLEDGE_CURATOR]
    lesson_id = uuid4().hex
    instruction = _INSTRUCTION
    if skill != "plan":
        instruction = instruction.replace("reference waypoints", f"correct {skill} answer")
    request = ModelRequest(
        profile, [
            {"role": "system", "content": role.instruction + "\n" + instruction},
            {"role": "user", "content": json.dumps({"family": family, "examples": examples}, ensure_ascii=False)},
        ], role.output_schema, [], role.model_budget, ModelTrace(lesson_id, 1),
    )
    try:
        draft = gateway.call(request, repair_invalid=False).parsed
    except (BudgetExceeded, InvalidStructuredOutput, ModelTimeout, ProviderError) as exc:
        store.append_event(db, "warn", "lesson", f"Không tạo được bài học: {family} · {type(exc).__name__}")
        return None
    assert isinstance(draft, dict)
    claim = draft["lesson"]
    if not allowed_claim(claim):
        store.append_event(db, "warn", "lesson", f"Bản nháp bài học bị loại: {family}")
        return None
    with write_transaction(db):
        # Another miner may have inserted a candidate while the model was working.
        if (family, label) in _blocked(db, skill):
            return None
        db.execute(
            """INSERT INTO lesson_candidates
               (lesson_id, status, claim, source_refs_json, scope, confidence, created_by, review_required,
                regression_suite) VALUES (?, 'CANDIDATE', ?, '[]', ?, 0.8, 'learner', 1, 'uav_ab')""",
            (lesson_id, claim, lesson_scope(skill, family)),
        )
        db.execute(
            """INSERT INTO uav_lesson_meta (lesson_id, family, error_label, episode_ids_json, created_at, skill)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (lesson_id, family, label, json.dumps([r["episode_id"] for r in rows[-4:]]), store.now(), skill),
        )
        store.append_event(db, "info", "lesson", f"Ứng viên bài học mới: {family}", lesson_id)
    return lesson_id
