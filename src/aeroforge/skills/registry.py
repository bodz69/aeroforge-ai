"""UAV skills available for research."""

from aeroforge.skills import calc, plan, preflight
from aeroforge.skills.base import Skill

SKILLS: dict[str, Skill] = {s.name: s for s in (plan.SKILL, preflight.SKILL, calc.SKILL)}


def get(name: str) -> Skill:
    try:
        return SKILLS[name]
    except KeyError:
        raise ValueError(f"Unknown UAV skill: {name}") from None
