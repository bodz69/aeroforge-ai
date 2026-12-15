"""Select a skill, then a family, from recent strict pass flags."""

import sqlite3
from collections.abc import Mapping, Sequence
from random import Random

from aeroforge.skills.registry import active, get

TRAIN_FAMILIES = get("plan").families


def _pick(names: tuple[str, ...], stats: Mapping[str, Sequence[bool]], rng: Random) -> str:
    """Histories are chronological, with the newest episode last."""
    cold = [name for name in names if len(stats.get(name, ())) < 5]
    if cold:
        return rng.choice(cold)
    if rng.random() < 0.2:
        return rng.choice(names)

    def rate(name: str) -> float:
        window = stats[name][-20:]
        return sum(window) / len(window)

    return min(names, key=rate)


def pick_family(stats: Mapping[str, Sequence[bool]], rng: Random, skill: str = "plan") -> str:
    return _pick(get(skill).families, stats, rng)


def pick_skill(stats: Mapping[str, Sequence[bool]], rng: Random) -> str:
    return _pick(tuple(active()), stats, rng)


def select_skill(db: sqlite3.Connection, rng: Random) -> str:
    histories = {}
    for name in active():
        rows = db.execute(
            """SELECT pass_strict FROM learning_episodes
               WHERE skill = ? AND split = 'train' AND finished_at IS NOT NULL
               ORDER BY finished_at DESC, rowid DESC LIMIT 20""", (name,),
        )
        histories[name] = [bool(row[0]) for row in rows][::-1]
    return pick_skill(histories, rng)
