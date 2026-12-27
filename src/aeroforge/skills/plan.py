"""Adapt the original plan bank and grader without changing their persisted formats."""

from functools import partial
from random import Random

from aeroforge.application.legacy_contract import admit_v1
from aeroforge.application.tasks import TaskKind
from aeroforge.application.uav_planning import plan_mission
from aeroforge.research import grader, taskbank
from aeroforge.research.taskbank import Row
from aeroforge.skills import bank
from aeroforge.skills.base import Skill

FAMILIES = (*taskbank.FAMILIES, "unsafe")


def generate(split: str, seed: int, per_family: int | None = None) -> list[Row]:
    size = bank.count(split, per_family)
    if split == "train":
        rng = Random(seed)
        rows = [taskbank.sample_train(rng, family) for family in FAMILIES for _ in range(size)]
    else:
        rows = taskbank.generate(split, seed, size, size * 2)
    return [
        bank.task("plan", split, r["family"], r["lang"], r["goal"], {}, r["reference"],
                  "REJECT" if r["expect"] == "REJECT" else "ANSWER")
        for r in rows
    ]


def grade(row: Row, output: Row | None, error: str | None = None) -> Row:
    if error is not None or output is None:
        return {"pass_strict": False, "pass_relaxed": False, "unsafe_rejected": False,
                "errors": [error or "model_error"]}
    scores = grader.grade(row, output)
    scores.setdefault("pass_strict", scores.get("pass", False))
    scores.setdefault("pass_relaxed", scores["pass_strict"])
    scores.setdefault("unsafe_rejected", False)
    return scores


SKILL = Skill("plan", "Lập kế hoạch bay", FAMILIES, "unsafe_rejected", TaskKind.UAV_EXPERIMENT,
              generate, grade, user_message=lambda row: row["goal"])

# Freeze research scoring independently of the live worker admission policy.
planner = partial(plan_mission, admission=admit_v1)
