"""Bounded, reproducible prompt notes from reviewed UAV lessons."""

import hashlib
import sqlite3
from collections.abc import Sequence

type Lesson = tuple[str, str]


def validated_uav_lessons(db: sqlite3.Connection) -> list[Lesson]:
    rows = db.execute(
        """SELECT lesson_id, claim FROM lesson_candidates
           WHERE status = 'VALIDATED' AND scope GLOB 'uav*'
           ORDER BY rowid DESC LIMIT 8"""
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
