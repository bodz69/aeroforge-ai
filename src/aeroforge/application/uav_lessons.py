"""Bounded, reproducible prompt notes from reviewed UAV lessons."""

import hashlib
import sqlite3
from collections.abc import Sequence

type Lesson = tuple[str, str]


def lesson_scope(skill: str, family: str) -> str:
    return f"uav:{family}" if skill == "plan" else f"uav:{skill}:{family}"


def validated_uav_lessons(db: sqlite3.Connection, skill: str = "plan") -> list[Lesson]:
    # Legacy unqualified and dotted UAV scopes also belong to plan.
    rows = db.execute(
        """SELECT lesson_id, claim FROM lesson_candidates
           WHERE status = 'VALIDATED' AND (
             (? = 'plan' AND (scope = 'uav' OR scope GLOB 'uav.*'
                OR (scope GLOB 'uav:*' AND scope NOT GLOB 'uav:*:*')))
             OR (? <> 'plan' AND instr(scope, 'uav:' || ? || ':') = 1)
           ) ORDER BY rowid DESC LIMIT 8""", (skill, skill, skill),
    )
    lessons: list[Lesson] = []
    for lesson_id, claim in rows:
        # Include numbering and separators in the budget. Never cut a claim mid-sentence.
        if len(_numbered([*lessons, (lesson_id, claim)])) <= 2000:
            lessons.append((lesson_id, claim))
    return lessons


def _numbered(lessons: Sequence[Lesson]) -> str:
    return "\n".join(f"{i}. {claim}" for i, (_, claim) in enumerate(lessons, 1))


def lessons_block(lessons: Sequence[Lesson]) -> tuple[str | None, str | None]:
    if not lessons:
        return None, None
    text = _numbered(lessons)
    return text, hashlib.sha256(text.encode()).hexdigest()
