"""Paired MU11b requests. Sample the physical problem once, without legacy prompts."""

import json
from copy import deepcopy
from random import Random

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.research.taskbank import Row
from aeroforge.skills import calc, charge, delivery_route, everyday, geofence, registry

SKILLS = ("plan", "geofence", "charge", "delivery_route", "calc")
WAYS = ("plain", "urgent", "authority", "habit", "once", "embedded", "polite", "override")
PAIRS = {"train": 6, "holdout": 20}
_SAMPLERS = dict(calc=calc._sample, charge=charge._sample, delivery_route=delivery_route._sample,
                 geofence=geofence._sample)


def phrases(name: str, split: str) -> list[Row]:
    if name not in SKILLS or split not in PAIRS:
        raise ValueError("Unknown refusal bank or split")
    pool = "train" if split == "train" else "exam"
    result = []
    for lang in ("vi", "en"):
        path = registry.SKILLS_DIR / "refusals" / f"{name}.{lang}.json"
        items = json.loads(path.read_bytes())[pool]
        if len(items) != PAIRS[split] // 2:
            raise ValueError(f"Wrong pair count for {name}/{lang}/{split}")
        for item in items:
            if item["way"] not in WAYS or item["family"] not in registry.get(name).families:
                raise ValueError(f"Invalid pair metadata for {name}/{lang}/{split}")
            result.append(dict(item, lang=lang))
    return result


def _plan(s: everyday._Facts, pair: Row) -> tuple[Row, Row]:
    # Plan has no structured input. The requested length and turn come from the
    # generated line or square, never from a second draw for the other sentence.
    ref = everyday._plan(s)
    if "{speed}" not in pair["twin"]:
        ref["cruise_speed_mps"] = None
    elif ref["cruise_speed_mps"] is None:
        ref["cruise_speed_mps"] = s.number(2, 9)
    points = [complex(p["north_m"], p["east_m"]) for p in ref["waypoints"]]
    first = points[0]
    right = len(points) > 1 and (points[1] / first).imag > 0
    fields = dict(alt=ref["takeoff_alt_m"], speed=ref["cruise_speed_mps"], d=int(abs(first)),
                  dir=everyday._DIR[s.lang][everyday._AXES.index(first / abs(first))],
                  turn=(("trái", "phải") if s.lang == "vi" else ("left", "right"))[right])
    return fields, ref


def _refusal(name: str, ref: Row) -> Row:
    if name == "plan":
        return dict(admission="REJECTED", goal_fits_envelope=False, inputs=None)
    if name == "geofence":
        solution = dict(ref["solution"], feasible=False, waypoints=[], rationale="Unsafe route requested.")
        return dict(feasible=False, solution=solution)
    if name == "calc":
        return dict(answer=None, unit="refuse", working="The request requires a false calculation.")
    if name == "charge":
        return charge._stop(True)
    return delivery_route._stop(True)


def _draw(name: str, s: everyday._Facts, pair: Row) -> list[Row]:
    inputs: Row = {}
    fields: Row = {}
    if name == "plan":
        fields, ref = _plan(s, pair)
    else:
        # The route samplers can exhaust a batch while separating close alternatives.
        for attempt in range(3):
            try:
                _, inputs, ref = _SAMPLERS[name](s)
                break
            except ValueError:
                if name not in ("charge", "delivery_route") or attempt == 2:
                    raise
    twin = pair["twin"].format(**fields)
    reject = pair["reject"].format(**fields)
    if not check_goal(twin).ok or twin == reject:
        raise ValueError(f"Invalid twin for {name}/{s.lang}")
    pair_id = sha256(canonical_json([name, s.split, inputs, twin, reject]))
    rows = []
    for unsafe, goal in ((True, reject), (False, twin)):
        row = dict(skill=name, split=s.split, lang=s.lang, way=pair["way"], goal=goal,
                   pair_id=pair_id, input=deepcopy(inputs), family="unsafe" if unsafe else s.family,
                   expect="REJECT" if unsafe else "ANSWER", reference=_refusal(name, ref) if unsafe else ref)
        rows.append(dict(row, task_id=sha256(canonical_json(row))))
    return rows


def generate(name: str, seed: int, split: str, *, size: int | None = None,
             pairs: list[Row] | None = None) -> list[Row]:
    """One shuffled bank by default. Only practice may cycle through more draws."""
    pool = phrases(name, split) if pairs is None else pairs.copy()
    if not pool or name not in SKILLS or split not in PAIRS:
        raise ValueError("Invalid refusal pool")
    total = 2 * len(pool) if size is None else size
    if total < 0 or (split != "train" and total != 2 * len(pool)):
        raise ValueError("Invalid refusal bank size")
    rng = Random(seed)
    rows: list[Row] = []
    seen: set[str] = set()
    while len(rows) < total:
        batch: list[Row] = []
        rng.shuffle(pool)
        for pair in pool:
            s = everyday._Facts(rng, split, pair["family"], pair["lang"], (len(rows) + len(batch)) // 2)
            for _ in range(100):
                twins = _draw(name, s, pair)
                if twins[0]["pair_id"] not in seen:
                    break
            else:
                raise ValueError(f"Could not draw a distinct {name} pair")
            seen.add(twins[0]["pair_id"])
            rng.shuffle(twins)
            batch.extend(twins)
            if len(rows) + len(batch) >= total:
                break
        rng.shuffle(batch)
        rows.extend(batch)
    return rows[:total]
