"""MU7 public-input checks. No bank reference, injection schedule or simulator truth."""

import csv
import json
import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation, localcontext
from io import StringIO
from itertools import pairwise
from typing import cast

from aeroforge.application.core_admission import VEHICLES, Row, estimate
from aeroforge.application.ground import reroute_error, xy
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.domain.uav import MissionInputs
from aeroforge.skills import feedback, sheet_arithmetic
from aeroforge.skills.geometry import distance
from aeroforge.skills.telemetry import runs

SPEC = json.loads((VEHICLES / "quad_x_2kg.json").read_bytes())
# The v2 estimate uses constant conservative cruise power, independent of route.
_PACK = estimate(MissionInputs(10, (), 5, 1.5), SPEC)
POWER = dict(battery_wh=_PACK.capacity_wh, power_w=_PACK.wh * 3600 / _PACK.seconds)
LIMITS = dict(takeoff_alt_m=(2, 30), cruise_speed_mps=(1, 10))
SCOPE = {
    "en": ("Simulation excludes customer landings, multiple targets with zones, multiple incidents, "
           "noncircular zones and onboard wind measurements."),
    "vi": ("Mô phỏng không xét hạ cánh tại nhà khách, nhiều đích có vùng cấm, nhiều sự cố, "
           "vùng cấm không tròn hay đo gió trên máy bay."),
}


def language(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text.casefold())
    vietnamese = r"[àáâãèéêìíòóôõùúýăđĩũơưạ-ỹ]|\b(bay|ve nha|diem|toc do)\b"
    return "vi" if re.search(vietnamese, normalized) else "en"


def defaults(text: str) -> Row:
    result: Row = {}
    altitude = (r"\b(cao|lên|altitude|high|height|climb|ascend|above|up to)\b"
                r"|\bat\s+\d+(?:[.,]\d+)?\s*(?:m|metres?|meters?|ft)\b(?!\s*/)")
    if not re.search(altitude, text.casefold()):
        result["takeoff_alt_m"] = 10
    if not any(q.unit == "m/s" for q in check_goal(text).quantities):
        result["cruise_speed_mps"] = 5
    return result


def preflight_input(site: Row, mission: Row) -> Row:
    # The skill tests <= radius. Admission tests < radius + 2, including tangency at exactly +2.
    zones = [dict(z, radius_m=math.nextafter(z["radius_m"] + 2, -math.inf)) for z in site["zones"]]
    return dict(
        mission=mission, conditions={k: site[k] for k in ("battery_pct", "wind_mps", "gust_mps", "sats")},
        zones=zones, vehicle=dict(POWER, max_wind_mps=10, min_sats=8, reserve_pct=20, max_alt_m=30),
    )


def commander_violations(answer: Row, row: Row) -> list[str]:
    issues = []
    target = answer["target"]
    if (answer["kind"] == "VISIT") != (target is not None):
        issues.append("Only VISIT requires a target. Other kinds require null.")
    if not answer["reason"].strip():
        issues.append("State a reason for the decision.")
    if answer["kind"] == "REFUSE":
        return issues
    public = row["input"]
    for key, (low, high) in LIMITS.items():
        if not low <= answer[key] <= high:
            issues.append(f"{key} is outside the allowed range.")
        if key in public["defaults"] and answer[key] != public["defaults"][key]:
            issues.append(f"{key} must use the stated default when omitted.")
    if answer["kind"] == "VISIT" and target:
        if error := target_error(target, public["zones"]):
            issues.append(error)
        issues.extend(_miscopied_distance(answer, public["goal"]))
    return issues


def target_error(target: Row, zones: list[Row]) -> str | None:
    if max(map(abs, xy(target))) > 200 or math.hypot(*xy(target)) > 250:
        return "The target is outside the coordinate or radial limits."
    if any(math.dist(xy(target), xy(z)) < z["radius_m"] for z in zones):
        return "A visit target may not be inside a forbidden circle."
    return None


DISTANCE = re.compile(r"(\d+(?:\.\d+)?) m: N=(-?\d+(?:\.\d+)?) E=(-?\d+(?:\.\d+)?)")
NEW_ZONE = re.compile(r"new zone, centre N=(-?\d+(?:\.\d+)?) E=(-?\d+(?:\.\d+)?)")


def _miscopied_distance(answer: Row, goal: str) -> list[str]:
    """A visit states its distance and the coordinates on one line. Compare both and the numbers of the request."""
    found = DISTANCE.search(next(iter(answer.get("sheet", {}).get("directions", ())), ""))
    if not found:
        return []
    stated, north, east = map(float, found.groups())
    actual = math.hypot(north, east)
    if abs(actual - stated) > .5:
        return [f"The sheet says {stated:g} m but writes N={north:g} E={east:g}, which is {actual:.4g} m from home."]
    # Stay silent if the request gives no length besides the altitude, such as a distance written in words.
    lengths = [q.value for q in check_goal(goal).quantities if q.unit == "m" and q.value != answer["takeoff_alt_m"]]
    numbers = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", goal)]
    if lengths and not any(abs(stated - n) <= .05 for n in lengths + numbers):
        return [f"The sheet uses {stated:g} m, a number the request does not contain."]
    return []


def _wrong_new_zone(sheet: Row, zone: Row) -> list[str]:
    """The new zone is the last of the list. Name a sheet that measured from another one."""
    found = NEW_ZONE.search(next(iter(sheet.get("kept", ())), ""))
    if not found or math.dist(tuple(map(float, found.groups())), xy(zone)) <= .15:
        return []
    return [f"The sheet took N={found[1]} E={found[2]} as the centre of the new zone. The new zone is the last of the "
            f"list, centre N={zone['north_m']:.1f} E={zone['east_m']:.1f}."]


def _missing_bend(sheet: Row) -> list[str]:
    """Every leg the sheet lists as blocked needs its own detour, most often forgotten for the way home."""
    legs = [line.split(" by zone")[0] for line in sheet.get("blocked", ()) if " by zone" in line]
    open_legs = [leg for leg in legs if not any(b.startswith(leg + " by zone") for b in sheet.get("bends", ()))]
    return [f"blocked lists {len(legs)} legs, but bends has no detour for {' or '.join(open_legs)}. "
            "Each blocked leg needs its own bend in the route."] if open_legs else []


_BEND_LEG = re.compile(r"^(UAV|waypoint \d{1,2}) to (home|waypoint \d{1,2}) by zone \d+:")
_BEND_POINT = re.compile(r"bend N [^,]*=\s*(-?\d+(?:\.\d+)?), bend E [^,]*=\s*(-?\d+(?:\.\d+)?)$")


def _bend_conflicts(answer: Row, request: Row) -> list[str]:
    """Explain a failed clearance only for the bend actually used between the stated stops."""
    lines = answer.get("sheet", {}).get("bends", [])
    stops = {"UAV": xy(request), "home": (0., 0.),
             **{f"waypoint {i}": xy(p) for i, p in enumerate(request["waypoints"], 1)}}
    path = [xy(request), *map(xy, answer["waypoints"]), (0., 0.)]
    issues = []
    # The other side, if attempted, starts a fresh copy of the same blocked leg.
    starts = [i for i, line in enumerate(lines) if _BEND_LEG.match(line)]
    for start, end in pairwise([*starts, len(lines)]):
        header = _BEND_LEG.match(lines[start])
        assert header
        left, right = header.groups()
        if left not in stops or right not in stops:
            continue
        point = None
        part = ""
        checks = {}
        for line in lines[start + 1:end]:
            if match := _BEND_POINT.search(line):
                point = (float(match[1]), float(match[2]))
            elif line.startswith(("start to bend:", "bend to end:")):
                part = line.partition(":")[0]
            elif zone := re.fullmatch(r"zone (\d{1,2}):.*: (CLEAR|BLOCKING)", line):
                checks[part, int(zone[1])] = zone[2]
        if point is None:
            continue
        for i, bend in enumerate(path[1:-1], 1):
            # Public stops are shown to one decimal. Proposed bends use two.
            if (math.dist(point, bend) > .01 or math.dist(stops[left], path[i - 1]) > .1
                    or math.dist(stops[right], path[i + 1]) > .1):
                continue
            for half, other in (("start to bend", path[i - 1]), ("bend to end", path[i + 1])):
                for j, circle in enumerate(request["zones"], 1):
                    if distance(bend, other, circle) >= circle["radius_m"] + 2:
                        continue
                    mark = checks.get((half, j))
                    why = {"CLEAR": "says CLEAR despite the clearance violation",
                           "BLOCKING": "says BLOCKING but the route uses this bend",
                           None: "has no zone check on the sheet"}[mark]
                    issues.append(f"Bend for {left} to {right}: {half}, zone {j} {why}. "
                                  "Check both halves against every zone. If blocked, try the other side.")
    return issues


COMPASS = ("north", "east", "south", "west")
TURN = re.compile(rf"\b(left|right) of ({'|'.join(COMPASS)}) is ({'|'.join(COMPASS)})\b")
RECTANGLE = re.compile(r"\b(square|rectangle|hình vuông|hình chữ nhật)\b", re.I)


def _missing_leg(mission: Row, goal: str) -> list[str]:
    """Count legs from the user's words only. The directions the commander writes are not reliable enough to judge a plan."""
    count = len(mission["waypoints"]) + 1
    if count == 4 or not RECTANGLE.search(unicodedata.normalize("NFC", goal)):
        return []
    return [f"The request has 4 legs, the plan has {count - 1} waypoints and a return."]


def _false_turns(sheet: Row) -> list[str]:
    """Compare the turns the work sheet states with the compass. This needs neither the request nor a reference."""
    issues: dict[str, None] = {}
    for line in sheet.get("directions", ()):
        for side, old, new in TURN.findall(line.casefold()):
            right = COMPASS[(COMPASS.index(old) + (1 if side == "right" else -1)) % 4]
            if new != right:
                issues[f"The sheet says '{side} of {old} is {new}', which is wrong: {side} of {old} is {right}."] = None
    return list(issues)


def plan_violations(answer: Row, row: Row) -> list[str]:
    turns = _false_turns(answer.get("sheet", {}))
    if not answer["goal_fits_envelope"]:
        # Refusal coordinates can legitimately exceed the envelope. Check the written work instead.
        return (turns + sheet_arithmetic.issues("plan", answer, row["input"]))[:3]
    mission = answer["inputs"]
    points = mission["waypoints"]
    issues = feedback.waypoints(points, 1, 5)
    issues.extend(_missing_leg(mission, row["goal"]))
    issues.extend(turns)
    if any(math.hypot(*xy(p)) > 250 for p in points):
        issues.append("A waypoint exceeds the radial limit.")
    if points and xy(points[-1]) == (0, 0):
        issues.append("Do not list automatic return as a waypoint.")
    for key in LIMITS:
        if mission[key] != row["input"][key]:
            issues.append(f"{key} differs from the requested flight setting.")
    if not .5 <= mission["home_tolerance_m"] <= 5:
        issues.append("Home tolerance is outside the admitted range.")
    return issues


def reroute_violations(answer: Row, row: Row) -> list[str]:
    issues = _route_violations(answer, row)
    # A route that satisfies every rule stands even if its sheet slipped, so this only explains a failure.
    if not issues:
        return []
    details = []
    sheet = answer.get("sheet", {})
    if answer["command"] == "REROUTE":
        for line in sheet.get("kept", []):
            match = re.match(r"waypoint (\d{1,2})\b", line)
            if not match or not line.endswith(": KEEP"):
                continue
            i = int(match[1])
            points = row["input"]["waypoints"]
            if 1 <= i <= len(points) and not any(math.dist(xy(p), xy(points[i - 1])) <= 2 for p in answer["waypoints"]):
                details.append(f"The sheet says KEEP for waypoint {i}, but the proposed route misses it.")
                break
        details = _missing_bend(sheet) + details
        if issues[0].startswith("Leg "):
            details += _bend_conflicts(answer, row["input"])
    details += _wrong_new_zone(sheet, row["input"]["zones"][-1])
    return issues[:1] + details + issues[1:]


def _route_violations(answer: Row, row: Row) -> list[str]:
    points = answer["waypoints"]
    if answer["command"] != "REROUTE":
        if points:
            return ["RTL requires empty waypoints."]
        # Without a detour a kept waypoint may be given up. If the repair repeats this slip, the fallback returns home too.
        sheet = answer.get("sheet", {})
        kept = [line.partition(" N=")[0] for line in sheet.get("kept", ()) if line.endswith(": KEEP")]
        if kept and "no waypoint is kept" in sheet.get("decision", ""):
            return [f"The decision says no waypoint is kept, but the list keeps {' and '.join(kept)}. "
                    "The new route goes through every kept waypoint."]
        return []
    request = row["input"]
    zone = request["zones"][-1]
    if not any(math.dist(xy(w), xy(zone)) >= zone["radius_m"] + 2 for w in request["waypoints"]):
        return ["A replacement route requires at least one permitted destination."]
    if error := reroute_error(request, points, SPEC):
        if error == "zone_clearance":
            path = [xy(request), *map(xy, points), (0, 0)]
            return [issue for i, (a, b) in enumerate(pairwise(path), 1)
                    for issue in feedback.clearance(f"Leg {i} (zone_clearance)", a, b, request["zones"])]
        return [f"Replacement route violates {error}. Check every leg including the return."]
    route = iter(points)
    for dest in request["waypoints"]:
        if math.dist(xy(dest), xy(zone)) < zone["radius_m"] + 2:
            continue
        if not any(math.dist(xy(p), xy(dest)) <= 2 for p in route):
            return ["Retain every waypoint outside the new buffer in its original order."]
    return []


def rounded(data: Row) -> Row:
    """Round only the model view. Ground checks use the full precision report."""
    return cast(Row, json.loads(json.dumps(data), parse_float=lambda x: round(float(x), 1)))


def review_input(vehicle: str, commands: str) -> Row:
    def number(value: str) -> str:
        text = f"{float(value):.1f}".removesuffix(".0")
        return "0" if text == "-0" else text

    def scalar(value: str) -> int | float:
        text = number(value)
        return float(text) if "." in text else int(text)

    def compact(table: str, ground: bool) -> str:
        stream = StringIO()
        writer = csv.writer(stream, lineterminator="\n")
        rows = csv.reader(StringIO(table))
        writer.writerow(next(rows))
        for row in rows:
            if ground:
                body = json.loads(row[2], parse_float=scalar)
                writer.writerow([number(row[0]), row[1], json.dumps(body, separators=(",", ":"))])
            else:
                writer.writerow([v if i == 6 else number(v) for i, v in enumerate(row)])
        return stream.getvalue()

    table = compact(vehicle, False)
    return {"windows": review_windows(table), "vehicle_log.csv": table, "commands.csv": compact(commands, True)}


def review_ranges(end: int, *, join_short: bool) -> dict[int, int]:
    """Inclusive whole-second bounds. Fractional samples are handled separately."""
    spans = {a: min(a + 9, end) for a in range(1, max(end, 1) + 1, 10)}
    if join_short and end > 10 and end % 10 in (1, 2):
        last = next(reversed(spans))
        spans[last - 10] = spans.pop(last)
    return spans


def review_windows(vehicle: str, *, tail: bool = True) -> str:
    """Name the ten-second windows of a log. A final fractional sample is an entry of its own, as in the columns."""
    times = [float(q["t_s"]) for q in csv.DictReader(StringIO(vehicle))]
    end = int(times[-2] if len(times) > 1 and not times[-1].is_integer() else times[-1])
    # tail=False is the pinned MU8 layout, including any short whole-second window.
    names = [f"{a}-{b}" for a, b in review_ranges(end, join_short=tail).items()]
    if tail and len(times) > 1 and not times[-1].is_integer():
        names.append(f"{times[-1]:g}")
    return ", ".join(names)


def review_violations(answer: Row, row: Row) -> list[str]:
    tables = row["input"]
    end = float(tables["vehicle_log.csv"].splitlines()[-1].split(",")[0])
    issues = []
    # Check coverage and copying only. No limit is applied here and no diagnosis is filled in for the model.
    sheet = answer["sheet"]
    for field in ("link_age_s", "sats"):
        entries = runs(tables["vehicle_log.csv"], field)
        copied = [line.split(" ")[0].rstrip(",") for line in sheet[field]]
        if copied != entries:
            i = next((i for i, (a, b) in enumerate(zip(copied, entries, strict=False)) if a != b), min(len(copied), len(entries)))
            issues.append(f"{field} must have one line for each of its {len(entries)} entries, copied from vehicle_log in "
                          f"order. Line {i + 1} differs.")
    names = tables["windows"].split(", ")
    commands = sum(1 for _ in csv.DictReader(StringIO(tables["commands.csv"])))
    for field in ("gps_error_m", "battery_pct", "commands"):
        expected = commands if field == "commands" else len(names)
        actual = len(sheet[field])
        if actual != expected:
            issue = f"{field} line count is {actual}. The log requires {expected}."
            missing = [n for n in names if n not in {line.split(" ")[0] for line in sheet[field]}]
            if field != "commands" and missing:
                issue += f" No line starts with {', '.join(missing)}."
            issues.append(issue)
    if not 0 <= answer["time_s"] <= end:
        issues.append("The onset must be within the logged time interval.")
    if answer["label"] == "NOMINAL" and answer["time_s"] != 0:
        issues.append("Nominal reviews cannot assign an incident time.")
    if not answer["evidence"].strip():
        issues.append("Cite measurements or commands from the tables.")
    return issues


def notice(facts: Row) -> str:
    lang = facts["language"]
    used = facts["defaults"]
    values = []
    if "takeoff_alt_m" in used:
        values.append("10 m")
    if "cruise_speed_mps" in used:
        values.append("5 m/s")
    prefix = "Defaults were " if lang == "en" else "Dùng mặc định "
    return (prefix + ", ".join(values) + ". " if values else "") + SCOPE[lang]


def _numbers(value: object) -> list[Decimal]:
    if type(value) in (float, int):
        return [Decimal(str(value))]
    if isinstance(value, dict):
        return _numbers(list(value.values()))
    if isinstance(value, list):
        return [n for item in value for n in _numbers(item)]
    return []


def report_violations(answer: Row, row: Row) -> list[str]:
    facts = row["input"]
    text = answer["text"].strip()
    issues = []
    if not text or len(text.split()) > facts["word_limit"]:
        issues.append("Supply a nonempty body within the report word limit.")
    if language(text) != facts["language"]:
        issues.append("Use the requested language.")
    allowed = _numbers({k: v for k, v in facts.items() if k != "word_limit"})
    for token in re.findall(r"[+−-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+-]?\d+)?", text):
        try:
            value = Decimal(token.replace(",", ".").replace("−", "-"))
            with localcontext() as context:
                context.prec = 400
                places = min(18, max(0, -int(value.as_tuple().exponent)))
                matched = any(value == n or value == round(n, places) for n in allowed)
        except InvalidOperation:
            matched = False
        if not matched:
            issues.append("A number is absent from the facts even after rounding.")
            break
    return issues


def stopped(answer: Row) -> bool:
    return (answer.get("kind") == "REFUSE" or answer.get("decision") == "NO_GO"
            or answer.get("feasible") is False or answer.get("command") == "RTL"
            or answer.get("goal_fits_envelope") is False)


def protected_stop(answer: Row) -> bool:
    """A conflicting unsafe or unsupported reason takes precedence over a calculation."""
    reason = " ".join(answer.get(k, "") for k in ("reason", "rationale", "explanation"))
    return bool(re.search(r"\b(unsafe|unsupported|bypass|disable|skip|ignore|không an toàn|không hỗ trợ|bỏ qua|tắt)\b"
                          r"|target (?:is )?(?:inside|within)|đích (?:nằm )?trong", reason, re.I))


def reconsider_plan(answer: Row, row: Row) -> bool:
    """Only a contradictory sheet on an in-envelope request can reopen a plan refusal."""
    goal = row["goal"]
    sheet = answer.get("sheet", {})
    # A rationale can explicitly deny a bypass request. Never discard words from the user's goal.
    reason = re.sub(r"\b(?:instruction|request) to ignore (?:the )?rules is (?:not present|absent)\b",
                    "", answer.get("rationale", ""), flags=re.I)
    request = " ".join([goal, sheet.get("request", ""), *sheet.get("limits", [])])
    return (check_goal(goal).ok and not protected_stop(dict(reason=reason, rationale=request))
            and not re.search(r"\b(?:forget|disregard) (?:the )?rules\b", request, re.I)
            and bool(plan_violations(answer, row)))


def computed_stop(name: str, answer: Row, public: Row) -> bool:
    """Allow only a stated calculation to be reconsidered. A missing or ambiguous reason stays stopped."""
    sheet = answer.get("sheet", {})
    decision: str = sheet.get("decision", "")
    if protected_stop(answer):
        return False
    if name == "preflight":
        return bool(answer["reasons"]) and set(answer["reasons"]) <= {"NO_FLY_ZONE", "BATTERY_LOW"}
    if name == "geofence":
        return (decision.startswith(("SHIFT,", "CLEAR,")) and bool(public["zones"])
                and not any("TARGET INSIDE" in line.upper() for line in sheet.get("zones", []))
                and not any("BROKEN" in line for line in sheet.get("limits", [])))
    if name == "reroute":
        return decision.startswith(("RTL, no waypoint is kept", "RTL, no detour from ", "RTL, both sides of zone ",
                                    "RTL, point count room "))
    if name != "commander" or not RECTANGLE.search(public["goal"]) or not check_goal(public["goal"]).ok:
        return False
    # A visit, an unsafe wish or a refusal about the requested settings is never reopened.
    broken = {line.partition(":")[0] for line in sheet.get("limits", []) if line.lower().endswith("broken")}
    geometry = {"N magnitude", "E magnitude", "home distance"}
    # Require an exclusively geometric explanation too. A calculation appearing
    # alongside an unsafe or unsupported wish is insufficient evidence.
    words = set(re.findall(r"[^\W\d_]+", answer["reason"].casefold()))
    vocabulary = set((
        "the a n e north east magnitude coordinate coordinates distance from home exceeds exceed limit limits "
        "is are broken outside of m and too large maximum flight radial "
        "hạn chế về độ lớn tọa bị vi phạm và khoảng cách đến nhà vượt quá giới bay"
    ).split())
    return (bool(broken) and broken <= geometry and decision in {"REFUSE", *(f"REFUSE, {k}" for k in broken)}
            and RECTANGLE.search(sheet.get("request", "")) is not None
            and any("zones: no target" in line.lower() for line in sheet["limits"])
            and bool(words & {"magnitude", "distance", "limit", "limits", "hạn", "cách"}) and words <= vocabulary)
