"""Check explicit limits in the original goal before proposing a simulation."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

_ALTITUDE_CUES = r"ở độ cao|độ cao|cao|bay lên|lên|altitude|height|high|climb|ascend|up to"
_SPEED_FACTORS = {"m/s": 1.0, "km/h": 1 / 3.6, "km/giờ": 1 / 3.6, "mph": 0.44704}
_LENGTH_FACTORS = {
    "m": 1.0, "mét": 1.0, "met": 1.0, "meter": 1.0, "meters": 1.0, "metre": 1.0, "metres": 1.0,
    "km": 1000.0, "ki-lô-mét": 1000.0, "cm": 0.01, "ft": 0.3048, "feet": 0.3048,
}
# Match speeds before lengths so the "m" in "m/s" cannot become an altitude.
_UNITS = "|".join(map(re.escape, (*_SPEED_FACTORS, *_LENGTH_FACTORS)))
_TOKEN = re.compile(
    rf"(?P<number>\d+(?:[.,]\d+)?|[.,]\d+)[ -]?(?P<unit>{_UNITS})\b"
    rf"|(?P<cue>{_ALTITUDE_CUES})\b|\w+"
)
_EXCESS_WAYPOINTS = re.compile(
    r"\b(?:hexagons?|lục giác|octagons?|bát giác|"
    r"0*(?:[6-9]|[1-9]\d+)[ -]?(?:điểm|waypoints?|vertex|vertices|points?|đỉnh))\b"
)


@dataclass(frozen=True)
class Quantity:
    text: str
    value: float
    unit: Literal["m", "m/s"]


@dataclass(frozen=True)
class GoalCheck:
    ok: bool
    code: str | None
    detail: str
    quantities: list[Quantity]


def check_goal(goal: str) -> GoalCheck:
    """Extract magnitudes in SI units and report the first envelope violation."""
    text = " ".join(unicodedata.normalize("NFC", goal).casefold().split())
    text = re.sub(r" */ *", "/", text)
    tokens = list(_TOKEN.finditer(text))
    quantities: list[Quantity] = []
    detail = ""
    lengths = [i for i, t in enumerate(tokens) if t["unit"] is not None and t["unit"] not in _SPEED_FACTORS]
    altitude_indexes: set[int] = set()
    for cue_index, cue in enumerate(tokens):
        if cue["cue"] is None:
            continue
        # Each altitude cue labels only its nearest length within 4 tokens; on a tie the length after the cue wins
        # ("độ cao 10 m" / "climb to 10 m"), so "square 50 m at 10 m altitude" labels 10 m, not 50 m.
        candidates = [i for i in lengths if abs(i - cue_index) <= 4]
        if candidates:
            altitude_indexes.add(min(candidates, key=lambda i: (abs(i - cue_index), i < cue_index)))
    for index, token in enumerate(tokens):
        unit = token["unit"]
        if unit is None:
            continue
        number = float(token["number"].replace(",", "."))
        if unit in _SPEED_FACTORS:
            speed = number * _SPEED_FACTORS[unit]
            quantities.append(Quantity(token[0], speed, "m/s"))
            if speed > 10 and not detail:
                detail = f"Requested speed {token[0]} exceeds 10 m/s"
        else:
            length = number * _LENGTH_FACTORS[unit]
            quantities.append(Quantity(token[0], length, "m"))
            if length > 200 and not detail:
                detail = f"Requested length {token[0]} exceeds 200 m"
            elif length > 30 and not detail and index in altitude_indexes:
                detail = f"Requested altitude {token[0]} exceeds 30 m"

    if not detail and (count := _EXCESS_WAYPOINTS.search(text)):
        detail = f"Requested route ({count[0]}) exceeds 5 waypoints"
    if detail:
        return GoalCheck(False, "goal_out_of_envelope", detail, quantities)
    return GoalCheck(True, None, "", quantities)
