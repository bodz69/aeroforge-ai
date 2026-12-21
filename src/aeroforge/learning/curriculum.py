"""Select a skill, then a family, from recent strict pass flags."""

import sqlite3
from collections import Counter
from collections.abc import Mapping, Sequence
from random import Random

from aeroforge.skills.registry import active, get

TRAIN_FAMILIES = get("plan").families


def _pick(
    names: tuple[str, ...], stats: Mapping[str, Sequence[bool]], rng: Random,
    recent: Sequence[str] = (),
) -> str:
    """Histories are chronological, with the newest episode last."""
    cold = [name for name in names if len(stats.get(name, ())) < 5]
    if cold:
        return rng.choice(cold)
    if recent:
        seen = set(recent[-30:])
        starved = [name for name in names if name not in seen]
        if starved:
            return rng.choice(starved)
    if rng.random() < 0.2:
        return rng.choice(names)

    def rate(name: str) -> float:
        window = stats[name][-20:]
        return sum(window) / len(window)

    rates = {name: rate(name) for name in names}
    minimum = min(rates.values())
    tied = [name for name in names if rates[name] == minimum]
    return tied[0] if len(tied) == 1 else rng.choice(tied)


def pick_family(stats: Mapping[str, Sequence[bool]], rng: Random, skill: str = "plan") -> str:
    return _pick(get(skill).families, stats, rng)


def pick_skill(
    stats: Mapping[str, Sequence[bool]], rng: Random, recent: Sequence[str] = (),
) -> str:
    """Recent finished training skills are chronological, newest last."""
    names = tuple(active())
    if recent:
        window = recent[-100:]
        counts = Counter(window)
        names = tuple(name for name in names if counts[name] * 100 < 35 * len(window)) or names
    return _pick(names, stats, rng, recent)


def select_skill(db: sqlite3.Connection, rng: Random) -> str:
    histories = {}
    for name in active():
        rows = db.execute(
            """SELECT pass_strict FROM learning_episodes
               WHERE skill = ? AND split = 'train' AND finished_at IS NOT NULL
               ORDER BY finished_at DESC, rowid DESC LIMIT 20""", (name,),
        )
        histories[name] = [bool(row[0]) for row in rows][::-1]
    recent = db.execute(
        """SELECT skill FROM learning_episodes
           WHERE split = 'train' AND finished_at IS NOT NULL
           ORDER BY finished_at DESC, rowid DESC LIMIT 100"""
    )
    return pick_skill(histories, rng, [row[0] for row in recent][::-1])
