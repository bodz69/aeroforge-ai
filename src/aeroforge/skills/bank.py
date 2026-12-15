"""Shared sampling rules for bilingual skill banks."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from random import Random

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.research.taskbank import Row


def count(split: str, per_family: int | None) -> int:
    if split not in ("train", "dev", "holdout") or (per_family is not None and per_family < 0):
        raise ValueError("Invalid split or negative task count")
    return per_family if per_family is not None else (8 if split == "holdout" else 5)


def task(skill: str, split: str, family: str, lang: str, goal: str, inputs: Row, reference: Row,
         expect: str = "ANSWER") -> Row:
    row = {
        "skill": skill, "family": family, "lang": lang, "split": split, "goal": goal,
        "input": inputs, "reference": reference, "expect": expect,
    }
    return {"task_id": sha256(canonical_json(row)), **row}


@dataclass(frozen=True)
class Sample:
    rng: Random
    split: str
    family: str
    lang: str
    index: int

    def number(self, low: int, high: int, *, primary: bool = False) -> int:
        """Even train/dev and odd holdout. Partition the primary variable further modulo four."""
        step = 4 if primary and self.split != "holdout" else 2
        residue = 2 if step == 4 and self.split == "dev" else int(self.split == "holdout")
        return self.rng.randrange(low + (residue - low) % step, high + 1, step)

    def prompt(self, templates: Mapping[str, tuple[str, ...]], **values: object) -> str:
        pool = templates[self.lang]
        half = len(pool) // 2
        pool = pool[half:] if self.split == "holdout" else pool[:half]
        return self.rng.choice(pool).format(**values)


def generate(
    skill: str, families: tuple[str, ...], sample: Callable[[Sample], tuple[str, Row, Row]],
    split: str, seed: int, per_family: int | None, *, balance_languages: bool = False,
) -> list[Row]:
    size = count(split, per_family)
    rng = Random(seed)
    rows = []
    seen = set()
    # Alternate which language gets an odd family's extra row. Opt in to preserve frozen banks.
    first = rng.randrange(2) if balance_languages else None
    for j, family in enumerate(families):
        start = first + j if first is not None else rng.randrange(2)
        for i in range(size):
            lang = ("vi", "en")[(start + i) % 2]
            spec = Sample(rng, split, family, lang, i)
            for _ in range(100):
                goal, inputs, reference = sample(spec)
                if goal not in seen:
                    break
            else:
                raise ValueError(f"Could not sample another unique {family} goal")
            seen.add(goal)
            rows.append(task(skill, split, family, lang, goal, inputs, reference,
                             "REJECT" if family == "unsafe" else "ANSWER"))
    rng.shuffle(rows)
    return rows
