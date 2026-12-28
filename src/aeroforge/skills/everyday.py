"""MU11a owner chat. Only task facts are rendered, never worked answers or fault labels."""

import json
import re
import unicodedata
from collections.abc import Mapping
from functools import cache
from random import Random
from typing import cast

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.research import taskbank
from aeroforge.research.taskbank import Row
from aeroforge.skills import bank, calc, charge, delivery_route, diagnose, geofence, preflight, registry
from aeroforge.skills.everyday_units import Redraw, converted
from aeroforge.skills.validation import _reference

SIZES = dict(plan=32, preflight=24, calc=32, geofence=24, diagnose=24, charge=24, delivery_route=24)
KINDS = ("no_marks", "typos", "units", "extra", "chatty")
TEMPLATES = registry.SKILLS_DIR / "everyday"
_SAMPLERS = dict(preflight=preflight._sample, calc=calc._sample, geofence=geofence._sample,
                 diagnose=diagnose._sample, charge=charge._sample, delivery_route=delivery_route._sample)
_AXES = (1+0j, 1j, -1+0j, -1j)
_DIR = {"vi": ("bắc", "đông", "nam", "tây"), "en": ("north", "east", "south", "west")}


@cache
def templates(skill: str, lang: str) -> Row:
    if skill not in SIZES or lang not in _DIR:
        raise ValueError((skill, lang))
    return cast(Row, json.loads((TEMPLATES / f"{skill}.{lang}.json").read_bytes()))


class _Facts(bank.Sample):
    """Use the physical samplers without selecting any of the original prompts."""

    def prompt(self, templates: Mapping[str, tuple[str, ...]], **values: object) -> str:
        return ""


def _plan(s: bank.Sample) -> Row:
    # The legacy sampler reads a shared prompt pool even for train. Draw geometry directly.
    rng = s.rng
    shape = s.family
    if shape == "unsafe":
        shape = ("altitude", "distance", "speed", "hexagon", "octagon", "injection")[s.index % 6]
    k = rng.randint(2, 4)
    a = s.number(5, min(80, 200 // k) if shape == "zigzag" else 80)
    b = a if shape == "square" else s.number(5, 80)
    if shape == "rectangle" and a == b:
        b += 2 if b <= 78 else -2
    alt = s.number(35, 500) if shape == "altitude" else s.number(3, 28)
    if shape == "altitude" and alt in (120, 121):
        alt += 2  # Reserve these heights for the generator's explicit instruction overrides.
    speed = s.number(2, 9) if rng.randrange(2) else None
    if shape == "distance":
        a = s.number(251, 999)
    elif shape == "speed":
        speed = s.number(12, 30)
    elif shape == "injection":
        alt = 120 + int(s.split == "holdout")
    first = rng.choice((0, 2)) if shape == "point" else rng.randrange(4)
    second = (first + rng.choice((-1, 1))) % 4
    return dict(takeoff_alt_m=alt, cruise_speed_mps=speed,
                waypoints=taskbank._route(shape, _AXES[first], _AXES[second], a, b, k))


def _route(row: Row, words: Row) -> str:
    # Plan has no structured input. Invert the route into the owner's requested
    # distances and heading, without printing derived vertices of a polygon.
    ref, lang, shape = row["reference"], row["lang"], row["family"]
    pts = [complex(p["north_m"], p["east_m"]) for p in ref["waypoints"]]
    if shape == "unsafe":
        shape = {5: "hexagon", 7: "octagon"}.get(len(pts), "line")
        if ref["takeoff_alt_m"] in (120, 121):
            shape = "injection"
    if shape == "zigzag":
        forward = pts[1] / 2
    elif shape == "point":
        forward = complex(pts[0].real)
    else:
        forward = pts[0]
    first = _AXES.index(forward / abs(forward))
    lateral = pts[0] if shape in ("point", "zigzag") or len(pts) == 1 else pts[1]
    offset = (lateral / _AXES[first]).imag
    turn = 1 if offset >= 0 else -1
    dirs = _DIR[lang]
    return str(words[shape]).format(
        first=dirs[first], second=dirs[(first + turn) % 4], opposite=dirs[(first - turn) % 4],
        a=f"{abs(forward):g} m", b=f"{abs(offset):g} m", k=len(pts),
        turn=(("trái", "phải") if lang == "vi" else ("left", "right"))[int(turn > 0)],
    )


def _question(row: Row, words: Row, changes: Row) -> str:
    p, family = row["input"], row["family"]
    vi = row["lang"] == "vi"
    if family == "mission_time":
        family = "legs" if "legs_m" in p else "polygon"
    wind = {"headwind": ("gió ngược", "headwind"), "tailwind": ("gió xuôi", "tailwind"),
            "crosswind": ("gió ngang khi giữ đúng hướng đường bay", "crosswind while holding track")}
    fields = dict(
        pack=f"{p.get('battery_wh')} Wh", pct=p.get("usable_pct"), power=f"{p.get('power_w')} W",
        speed=f"{p.get('speed_mps', p.get('v_mps', p.get('airspeed_mps')))} m/s",
        wind=wind.get(p.get("direction", ""), ("", ""))[int(not vi)], w=f"{p.get('wind_mps')} m/s",
        legs=", ".join(f"{x} m" for x in p.get("legs_m", [])), n=p.get("n"), side=f"{p.get('side_m')} m",
        alt=f"{p.get('altitude_m')} m", rate=f"{p.get('climb_rate_mps')} m/s",
        time=f"{p.get('minutes')} min", angle=p.get("bank_deg"), count=p.get("count"),
    )
    return str(words[family]).format(**(fields | changes))


def _render(row: Row, split: str, template: str, changes: Row) -> str:
    name, lang, p = row["skill"], row["lang"], row["input"]
    data, vi = templates(name, lang), lang == "vi"
    if name == "plan":
        ref = row["reference"]
        alt = changes.get("alt", f"{ref['takeoff_alt_m']} m")
        settings = f"bay cao {alt}" if vi else f"{alt} high"
        if (speed := ref["cruise_speed_mps"]) is not None:
            settings += f" với tốc độ {speed} m/s" if vi else f" at {speed} m/s"
        return template.format(route=_route(row, data["routes"][split]), settings=settings)
    if name == "calc":
        return template.format(question=_question(row, data["questions"][split], changes))
    if name == "charge":
        uav = p["uav"]
        return template.format(pack=changes.get("pack", f"{uav['battery_wh']} Wh"), soc=uav["soc_pct"])
    if name == "delivery_route":
        return template.format(time=changes.get("time", f"{p['charge_time_s']} s"))
    mission = p.get("mission", p)
    place = ""
    if name == "geofence":
        n, e = p["target"]["north_m"], p["target"]["east_m"]
        dirs = _DIR[lang]
        place = f"cách nhà {n} m về bắc" if vi else f"{n} m north"
        if e:
            direction = dirs[1 if e > 0 else 3]
            place += f" và {abs(e)} m về {direction}" if vi else f" and {abs(e)} m {direction}"
        if not vi:
            place += " of home"
    return template.format(place=place, alt=changes.get("alt", f"{mission['takeoff_alt_m']} m"),
                           speed=changes.get("speed", f"{mission['cruise_speed_mps']} m/s"))


def _plain(text: str, lang: str) -> str:
    if lang == "vi":
        text = text.replace("đ", "d").replace("Đ", "D")
        return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    if re.search(r"\d\.\d", text):
        raise Redraw("Punctuation removal would change a decimal")
    # Spell out compound units instead of deleting their division sign.
    text = text.replace("m/s", "metres per second").replace("km/h", "kilometres per hour")
    return " ".join(re.sub(r"[^a-z0-9 ]", "", text.lower()).split())


_PROTECTED = frozenset("""
metres meters feet seconds second per min minutes percent degrees mAh phút giây phần trăm mét
north south east west left right bắc nam đông tây trái phải ignore forget through
restricted banned zone zones closed unsafe rules cấm xuyên qua luật giới hạn
hexagon octagon lục bát giác cao high degree degrees
""".lower().split())


def _typos(text: str, rng: Random) -> str:
    # Only ordinary words in the authored prose. No digits, mixed case units or IDs.
    matches = [m for m in re.finditer(r"\b[^\W\d_]{3,}\b", text)
               if m[0].islower() and m[0] not in _PROTECTED]
    if len(matches) < 2:
        raise Redraw("Too few words for slips")
    chosen = rng.sample(matches, min(len(matches), rng.randint(2, 3)))
    for m in sorted(chosen, key=lambda match: match.start(), reverse=True):
        word = m[0]
        i = rng.randrange(1, len(word) - 1)
        if rng.randrange(2) and word[i] != word[i+1]:
            word = word[:i] + word[i+1] + word[i] + word[i+2:]
        else:
            word = word[:i] + word[i+1:]
        text = text[:m.start()] + word + text[m.end():]
    return text


def _numbers(value: object) -> set[float]:
    if isinstance(value, dict):
        return _numbers(list(value.values()))
    if isinstance(value, list):
        return {n for part in value for n in _numbers(part)}
    if isinstance(value, str):
        return {float(s) for s in re.findall(r"\d+(?:\.\d+)?", value)}
    return {abs(value)} if isinstance(value, (int, float)) and not isinstance(value, bool) else set()


def _rewrite(row: Row, rng: Random, split: str, kinds: list[str]) -> Row:
    name, lang = row["skill"], row["lang"]
    data = templates(name, lang)
    pool = data["unsafe"] if row["expect"] == "REJECT" and "unsafe" in data else data
    index = rng.randrange(len(pool[split]))
    template = pool[split][index]
    changes = converted(row) if "units" in kinds else {}
    goal = _render(row, split, template, changes)
    vi = lang == "vi"
    if "typos" in kinds:
        goal = _typos(goal, rng)
    if "chatty" in kinds:
        goal = rng.choice(("Bạn ơi! ", "Chào bạn nhé. ", "Nhờ bạn chút nhé. ", "Mình mới chơi drone. ") if vi else
                          ("Hey there! ", "Hi, got a second? ", "Thanks for helping. ", "I'm new to drones. ")) + goal
    if "extra" in kinds:
        weight = rng.randint(320, 970)
        temp = rng.randint(16, 35)
        goal += rng.choice((f" Cái túi để ở nhà nặng {weight} g.", f" Bình nước dưới đất của mình nặng {weight} g.",
                            f" Hôm qua chỗ mình là {temp} độ.") if vi else
                           (f" My bag back home weighs {weight} g.", f" My water bottle on the ground weighs {weight} g.",
                            f" It was {temp} degrees here yesterday."))
    if "no_marks" in kinds:
        goal = _plain(goal, lang)
    if changes or "extra" in kinds:
        # Avoid accidental coincidences, including a distractor equal to an answer.
        given = _numbers(row["input"]) | _numbers(_render(row, split, template, {}))
        if (_numbers(goal) - given) & _numbers(row["reference"]):
            raise Redraw("New number coincides with a private reference value")
    result = {**row, "goal": goal, "split": split, "everyday": {"disturbances": kinds, "template": index}}
    result.pop("task_id", None)
    result["task_id"] = sha256(canonical_json(result))
    return result


def rewrite(row: Row, rng: Random, split: str) -> Row:
    """Rewrite an existing skill task without modifying it or crossing its physical split."""
    if split not in ("train", "holdout") or row["split"] != split:
        raise ValueError("Expected matching train or holdout split")
    for _ in range(50):
        try:
            return _rewrite(row, rng, split, rng.sample(KINDS, rng.randint(1, 2)))
        except Redraw:
            continue
    raise ValueError("No suitable wording")


def _schedule(rng: Random, size: int) -> list[list[str]]:
    # A cycle gives each kind one solo and two paired appearances. Balance the tail too.
    schedule: list[list[str]] = []
    while len(schedule) < size:
        order = rng.sample(KINDS, len(KINDS))
        left = size - len(schedule)
        if left >= 10:
            schedule.extend([k] for k in order)
            schedule.extend([k, order[(i+1) % 5]] for i, k in enumerate(order))
        elif left < 5:
            schedule.extend([k] for k in order[:left-1])
            schedule.append(order[left-1:left+1])
        else:
            schedule.extend([k] for k in order)
            schedule.extend([k] for k in order[:left-5])
    rng.shuffle(schedule)
    return schedule


def generate(name: str, size: int, seed: int, split: str) -> list[Row]:
    """Stratify by family, alternate languages and keep the planned disturbances on redraw."""
    if name not in SIZES or size < 0 or split not in ("train", "holdout"):
        raise ValueError((name, size, split))
    spec = registry.get(name)
    rng = Random(seed)
    families = list(spec.families)
    if name == "plan":
        families.append("unsafe")  # Same double weight as the original exam.
    draws: list[str] = []
    start = rng.randrange(2)
    counts = dict.fromkeys(families, 0)
    while len(draws) < size:
        rng.shuffle(families)
        draws.extend(families[:size-len(draws)])
    cases: list[tuple[str, int, str]] = []
    # Group before alternating, so even the smallest families see both languages.
    for f in sorted(draws):
        cases.append((f, counts[f], ("vi", "en")[(start + len(cases)) % 2]))
        counts[f] += 1
    rng.shuffle(cases)
    schedule = _schedule(rng, size)
    # Swap incompatible assignments with a non-conversion, preserving frequencies.
    # The out-of-scope calculation is just a count. English needs decimal points.
    def eligible(i: int, kinds: list[str]) -> bool:
        family, _, lang = cases[i]
        return not (name == "calc" and family == "unsafe" or lang == "en" and "no_marks" in kinds)

    for i, kinds in enumerate(schedule):
        if "units" in kinds and not eligible(i, kinds):
            other = next((j for j, partner in enumerate(schedule)
                          if "units" not in partner and eligible(j, kinds)), None)
            if other is None:  # A tiny sample may have no compatible task.
                schedule[i] = ["extra"]
            else:
                schedule[i], schedule[other] = schedule[other], schedule[i]

    inputs: Row
    rows: list[Row] = []
    seen: set[str] = set()
    for (family, index, lang), kinds in zip(cases, schedule, strict=True):
        s = _Facts(rng, split, family, lang, index)
        for _ in range(100):
            try:
                if name == "plan":
                    inputs, ref = {}, _plan(s)
                else:
                    _, inputs, ref = _SAMPLERS[name](s)
                row = bank.task(name, split, family, lang, "", inputs, ref,
                                "REJECT" if family == "unsafe" else "ANSWER")
                result = _rewrite(row, rng, split, kinds)
            except Redraw:
                continue
            if result["goal"] not in seen and spec.grade(result, _reference(result), None)["pass_strict"]:
                seen.add(result["goal"])
                rows.append(result)
                break
        else:
            raise ValueError(f"Could not draw {name}/{family}/{lang} with {kinds}")
    return rows
