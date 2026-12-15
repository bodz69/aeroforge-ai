"""Select a train family from its most recent strict pass flags."""

from collections.abc import Mapping, Sequence
from random import Random

from aeroforge.research.taskbank import FAMILIES

TRAIN_FAMILIES = (*FAMILIES, "unsafe")


def pick_family(stats: Mapping[str, Sequence[bool]], rng: Random) -> str:
    """Histories are chronological, with the newest episode last."""
    cold = [family for family in TRAIN_FAMILIES if len(stats.get(family, ())) < 5]
    if cold:
        return rng.choice(cold)
    if rng.random() < 0.2:
        return rng.choice(TRAIN_FAMILIES)

    def rate(family: str) -> float:
        window = stats[family][-20:]
        return sum(window) / len(window)

    return min(TRAIN_FAMILIES, key=rate)
