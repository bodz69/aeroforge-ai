"""Offline MU7 work sheets for examples and grading. Never used by the live pipeline."""

import csv
import math
import re
from io import StringIO
from itertools import groupby, pairwise

from aeroforge.application.commander_rules import review_ranges
from aeroforge.skills.telemetry import runs

if __package__:
    from .skill_sheets import circle
else:
    from skill_sheets import circle


def n(x, k=2):
    s = f"{x:.{k}f}".rstrip("0").rstrip(".") if k else f"{x:.0f}"
    return "0" if s in ("-0", "") else s


def r(x, k=2):
    return float(n(x, k))


def b(x, k=2):
    s = n(x, k)
    return f"({s})" if s[0] == "-" else s


def sub(a, c, k=2):
    return r(a - c, k), f"{n(a, k)} - {b(c, k)} = {n(a - c, k)}"


def root(p, q):
    v = r(math.sqrt(p + q))
    return v, f"sqrt({n(p)} {'-' if q < 0 else '+'} {n(abs(q))}) = sqrt({n(p + q)}) = {n(v)}"


def length(x, y):
    """The root of two squares, the squares written out."""
    return root(r(x * x), r(y * y))


def point(p):
    return r(p["north_m"]), r(p["east_m"])


def rows(points):
    return [{"north_m": p, "east_m": q} for p, q in points]


def at(p):
    return f"N={n(p[0])} E={n(p[1])}"


def leg(a, c):
    x, xs = sub(c[0], a[0])
    y, ys = sub(c[1], a[1])
    d, ds = length(x, y)
    return x, y, d, f"N {xs}, E {ys}, d = {ds}"


def shift(c, k, u, minus):
    """c - k*u or c + k*u, the product first."""
    e = r(k * u)
    v = r(c - e if minus else c + e)
    sign = "-" if minus else "+"
    return v, f"{n(c)} {sign} {n(k)}*{b(u, 3)} = {n(c)} {sign} {b(e)} = {n(v)}"


def bend(start, end, x, y, d, along, side, z, flip=False):
    """One bend beside the circle, on the side of the leg that is away from its centre."""
    c, R = point(z), r(z["radius_m"] + 3)
    m = r(along / d)
    rest, rs = sub(d, m)
    diff, ds = sub(rest, m)
    L = rest if diff < 0 else m
    room, ls = sub(L, R)
    first = (f"centre {at(c)}, radius {n(z['radius_m'])}, m = {n(along)}/{n(d)} = {n(m)}, "
             f"rest {rs}, rest - m {ds}, {'negative' if diff < 0 else 'not negative'}: L = {n(L)}, "
             f"R = {n(z['radius_m'])} + 3 = {n(R)}, L - R {ls}")
    if room < 1:
        # Near L = R the tangent grows without bound. Try a perpendicular leg at the nearer end.
        c = end if diff < 0 else start
        k = r(2 * R)
        s = [f"{first}, below 1: base {'end' if diff < 0 else 'start'} {at(c)}, k = 2*{n(R)} = {n(k)}"]
    else:
        q, qs = root(r(L * L), -r(R * R))
        k = r(r(R * L) / q)
        s = [f"{first}, at least 1: base centre, q = sqrt({n(L)}*{n(L)} - {n(R)}*{n(R)}) = {qs}, "
             f"k = {n(R)}*{n(L)}/{n(q)} = {n(R * L)}/{n(q)} = {n(k)}"]
    u, v = r(x / d, 3), r(y / d, 3)
    neg = (side < 0) != flip
    (N, ns), (E, es) = shift(c[0], k, v, not neg), shift(c[1], k, u, neg)
    why = ("the other side" if flip else "side is negative" if side < 0 else "side is not negative")
    s.append(f"uN = {n(x)}/{n(d)} = {n(u, 3)}, uE = {n(y)}/{n(d)} = {n(v, 3)}, {why}: bend N = {ns}, bend E = {es}")
    return (N, E), s


def reroute(q):
    """q as the model sees it: numbers with one decimal, the last zone is the new one."""
    here, zones = (q["north_m"], q["east_m"]), q["zones"]
    new = next((z for z in zones if z.get("new")), zones[-1])
    need = r(new["radius_m"] + 2)
    sheet = {"kept": [f"new zone, centre {at(point(new))}, need {n(new['radius_m'])} + 2 = {n(need)}"]}
    kept = []
    for i, w in enumerate(q["waypoints"], 1):
        x, xs = sub(w["north_m"], new["north_m"])
        y, ys = sub(w["east_m"], new["east_m"])
        d, ds = length(x, y)
        room, line = sub(d, need)
        sheet["kept"].append(f"waypoint {i} {at(point(w))}: N {xs}, E {ys}, {ds}, room {line}, "
                             + ("negative: DROP" if room < 0 else "not negative: KEEP"))
        if room >= 0:
            kept.append((f"waypoint {i}", point(w)))
    sheet.update(legs=[], zones=[], blocked=[], bends=[], decision="", route=[])
    if not kept:
        sheet["decision"] = "RTL, no waypoint is kept"
        return sheet, {"command": "RTL", "waypoints": []}
    stops = [("UAV", here), *kept, ("home", (0, 0))]
    # Finish every zone check before attempting any bend, even if the first bend fails.
    legs = []
    for (an, a), (cn, c) in pairwise(stops):
        x, y, d, s = leg(a, c)
        sheet["legs"].append(f"{an} to {cn}: {s}")
        endpoints = f"from {at(a)} to {at(c)}"
        block = None
        for i, z in enumerate(zones, 1):
            hit, along, side, line = circle(a, x, y, d, z)
            sheet["zones"].append(f"{an} to {cn}, zone {i}: {endpoints}, {line}")
            if hit:
                if block:
                    diff, line = sub(along, block[1])
                    sheet["zones"].append(f"along zone {i} minus zone {block[0]}: {line}, "
                                          + ("negative: use this zone" if diff < 0 else "not negative: keep earlier zone"))
                    if diff >= 0:
                        continue
                summary = (f"{an} to {cn} by zone {i}: {endpoints}, leg N {n(x)}, E {n(y)}, "
                           f"d {n(d)}, along {n(along)}, side {n(side)}")
                block = i, along, side, summary
        if block:
            sheet["blocked"].append(block[-1])
        legs.append((an, a, cn, c, x, y, d, block))

    route, why = [], ""
    for an, a, cn, c, x, y, d, block in legs:
        if block:
            i, along, side, summary = block
            for flip in (False, True):
                sheet["bends"].append(summary)
                B, lines = bend(a, c, x, y, d, along, side, zones[i - 1], flip)
                sheet["bends"].extend(lines)
                bad = False
                for (pn, p), (tn, t) in ((("start", a), ("bend", B)), (("bend", B), ("end", c))):
                    x1, y1, d1, s1 = leg(p, t)
                    sheet["bends"].append(f"{pn} to {tn}: {s1}")
                    for j, other in enumerate(zones, 1):
                        hit, *_, line = circle(p, x1, y1, d1, other)
                        sheet["bends"].append(f"zone {j}: {line}")
                        bad |= hit
                    if bad:
                        break
                for axis, value in zip(("N", "E"), B):
                    room, line = sub(200, abs(value))
                    sheet["bends"].append(f"{axis} room {line}, " + ("negative: blocked" if room < 0 else "not negative: OK"))
                    if room < 0:
                        bad = True
                if not bad:
                    route.append((f"bend {at(B)}", B))
                    why = ""
                    break
                why = f"both sides of zone {i} are blocked"
            if why:
                break
        if cn != "home":
            route.append((f"{cn} {at(c)}", c))
    count_room, line = sub(5, len(route))
    if not why and count_room < 0:
        why = f"point count room {line}, negative"
    if why:
        sheet["decision"] = f"RTL, {why}"
        return sheet, {"command": "RTL", "waypoints": []}
    sheet["decision"] = f"REROUTE, point count room {line}, not negative"
    sheet["route"] = [s for s, _ in route]
    return sheet, {"command": "REROUTE", "waypoints": rows([p for _, p in route])}


# Parse only the practice vocabulary. No scoring references or incident metadata.
DIRECTIONS = {
    "north": (1, 0), "east": (0, 1), "south": (-1, 0), "west": (0, -1),
    "bắc": (1, 0), "đông": (0, 1), "nam": (-1, 0), "tây": (0, -1),
}


def commander(inp):
    goal = inp["goal"].lower()
    vi = "phía" in goal or "hướng" in goal
    alt = re.search(r"(?:altitude|độ cao) (\d+) m", goal)
    speed = re.search(r"(?:speed|tốc độ) (\d+) m/s", goal)
    h, v = int(alt[1]) if alt else 10, int(speed[1]) if speed else 5
    heading = next(k for k in DIRECTIONS if re.search(rf"\b{k}\b", goal))
    x, y = DIRECTIONS[heading]
    lengths = [int(s) for s in re.findall(r"(\d+) m\b", goal.split(", altitude")[0].split(", độ cao")[0]
                                          .split(", speed")[0].split(", tốc độ")[0])]
    shape = re.search("square|rectangle|hình vuông|hình chữ nhật", goal)
    kind = "SHAPE" if shape else "VISIT"
    request = (f"{shape[0] if shape else 'one target'}, {', '.join(map(str, lengths))} m, "
               f"altitude {h} m{'' if alt else ' by default'}, speed {v} m/s{'' if speed else ' by default'}")
    a, side = lengths[0], lengths[-1]
    dest = (x*a, y*a)
    directions = [f"{heading} {a} m: {at(dest)}"]
    if shape:
        right = bool(re.search("right|phải", goal))
        turn = "right" if right else "left"
        u, w = (-y, x) if right else (y, -x)
        for vector in ((u*side, w*side), (-x*a, -y*a), (-u*side, -w*side)):
            directions.append(f"{turn} 90 degrees: {at(vector)}")
        directions[-1] += " (automatic return)"
        dest = (x*a + u*side, y*a + w*side)
    limits, broken = [], []

    def check(name, left, right):
        room, line = sub(left, right)
        limits.append(f"{name}: room {line}, " + ("negative: broken" if room < 0 else "not negative: OK"))
        if room < 0:
            broken.append(name)

    check("minimum altitude", h, 2)
    check("maximum altitude", 30, h)
    check("minimum speed", v, 1)
    check("maximum speed", 10, v)
    check("waypoint count", 5, 3 if shape else 1)
    check("N magnitude", 200, abs(dest[0]))
    check("E magnitude", 200, abs(dest[1]))
    d, line = length(*dest)
    limits.append(f"farthest {at(dest)}, distance {line}")
    check("home distance", 250, d)
    if shape:
        limits.append("Zones: no target")
    else:
        for i, z in enumerate(inp["zones"], 1):
            dx, sx = sub(dest[0], z["north_m"])
            dy, sy = sub(dest[1], z["east_m"])
            d, line = length(dx, dy)
            limits.append(f"target {at(dest)}, zone {i} centre {at(point(z))}: N {sx}, E {sy}, distance {line}")
            check("target outside circle", d, z["radius_m"])
    limits.append("All limits checked: stop")
    decision = "REFUSE" if broken else kind
    reasons = {
        "SHAPE": ("Fly the requested shape.", "Bay đúng hình yêu cầu."),
        "VISIT": ("Visit one point and return.", "Đến một điểm rồi về nhà."),
        "REFUSE": ("The target is inside a zone.", "Điểm đến nằm trong vùng cấm."),
    }
    reason = reasons[decision][vi]
    if broken and broken[0] != "target outside circle":
        reason = "Vượt giới hạn bay." if vi else "Outside flight limits."
    sheet = dict(request=request, directions=directions, limits=limits,
                 decision=decision + (", " + broken[0] if broken else ""))
    return dict(sheet=sheet, target=rows([dest])[0] if decision == "VISIT" else None,
                takeoff_alt_m=h, cruise_speed_mps=v, reason=reason, kind=decision)


def _review_columns(inp, *, extended=False):
    """Shared MU7/MU8 checks on the printed samples, including the fractional tail."""
    log = [{k: float(v) for k, v in row.items() if k != "mode"}
           for row in csv.DictReader(StringIO(inp["vehicle_log.csv"]))]
    windows, found = {}, {}
    end = int(log[-1]["t_s"])
    spans = review_ranges(end, join_short=not extended)
    for q in log:
        t = q["t_s"]
        start = 10 * max(0, (math.ceil(t) - 1) // 10) + 1
        if q is log[-1] and not t.is_integer() and windows:
            start = next(reversed(windows)) if extended else t
        elif start not in spans:
            start = next(reversed(spans))
        windows.setdefault(start, []).append(q)

    def result(field, label, hit, bad=None):
        if hit is None:
            return "ok"
        if extended and bad:
            # A continuing breach must still show the transition from good to bad.
            i = log.index(hit)
            first = 1 if field == "sats" else 0
            while i > first and bad(log[i - 1][field]):
                i -= 1
            hit = log[i]
        when = hit["t_s"]
        found.setdefault(label, (when, f"{field} {n(hit[field])} at second {n(when)}"))
        last = max((q for q in log if q["t_s"] < when), key=lambda q: q["t_s"], default=None)
        if extended and field == "sats" and last is log[0]:
            last = None
        before = f"second {n(last['t_s'])} has {n(last[field])}, " if last else ""
        return f"BROKEN, {before}second {n(when)} has {n(hit[field])}"

    sheet = {key: [] for key in ("link_age_s", "sats", "gps_error_m", "battery_pct", "commands")}
    checks = (("link_age_s", 1.5, lambda v: v > 1.5, "LINK_LOSS"), ("sats", 6, lambda v: v < 6, "GPS_LOSS"),
              ("gps_error_m", 10, lambda v: v > 10, "GPS_GLITCH"))
    if not extended:
        # These two rarely change. Copying their entries shows every change, long rows of equal windows hid it.
        for key, limit, bad, label in checks[:2]:
            for entry in runs(inp["vehicle_log.csv"], key):
                span, _, value = entry.partition(":")
                first, _, last = span.partition("-")
                startup = key == "sats" and float(first) == log[0]["t_s"]
                if startup and not last:
                    sheet[key].append(f"{entry} startup, ok")
                    continue
                broken = bad(float(value))
                if broken:
                    when = log[1]["t_s"] if startup else float(first)
                    found.setdefault(label, (when, f"{key} {n(float(value))} at second {n(when)}"))
                sheet[key].append(f"{entry} limit {n(limit)}: " + ("BROKEN" if broken else "ok"))
        checks = checks[2:]
    before = log[0]
    for start, rows in windows.items():
        span = f"{start}-{spans[start]}" if isinstance(start, int) else n(start)
        for key, limit, bad, label in checks:
            samples = rows[1:] if key == "sats" and rows[0] is log[0] else rows
            if not samples:
                sheet[key].append(f"{span} startup only, ok")
                continue
            word, extreme = ("lowest", min) if key == "sats" else ("highest", max)
            top = extreme(q[key] for q in samples)
            hit = next((q for q in samples if bad(q[key])), None)
            values = [n(q[key]) for q in samples]
            if extended:
                values = [v for v, _ in groupby(values)]
            sheet[key].append(f"{span} values {' '.join(values)}, "
                              f"{word} {n(top)}, limit {n(limit)}: " + result(key, label, hit, bad))
        hit = next((q for p, q in pairwise([before, *rows]) if p["battery_pct"] - q["battery_pct"] > 5), None)
        charge = f"from {n(before['battery_pct'])} to {n(rows[-1]['battery_pct'])}"
        if extended:
            changes = groupby(q["battery_pct"] for q in [before, *rows])
            charge = "values " + " ".join(n(v) for v, _ in changes) + ", fall limit 5"
        sheet["battery_pct"].append(f"{span} {charge}: " + result("battery_pct", "BATTERY_DROP", hit))
        before = rows[-1]
    for row in csv.DictReader(StringIO(inp["commands.csv"])):
        t, command = float(row["t_s"]), row["command"]
        changed = command == "SET_ZONES" and t > 0
        if changed:
            found.setdefault("AIRSPACE_CHANGE", (t, f"SET_ZONES at second {n(t)}"))
        zones = command == "SET_ZONES"
        sheet["commands"].append(f"{n(t)} {command}: " + ("later than 0, BROKEN, zones changed in flight" if changed
                                                         else "at 0, known zones, ok" if zones else "ok"))
    return log, windows, sheet, found


def flight_review(inp):
    _, _, sheet, found = _review_columns(inp)
    sheet["broken"] = [f"{label} from second {n(t)}" for label, (t, _) in found.items()]
    label, (second, evidence) = min(found.items(), key=lambda item: item[1][0],
                                    default=("NOMINAL", (0, "every window ok")))
    return dict(sheet=sheet, evidence=evidence, label=label, time_s=second)


def _motor_readings(samples):
    """Keep the time of each four-motor entry, including runs cut by a window."""
    # The column view always starts a new entry at a fractional time.
    for (motors, _), group in groupby(samples, key=lambda q: (q["motor_values"], q["t_s"] % 1)):
        run = list(group)
        stamp = n(run[0]["t_s"])
        if len(run) > 1:
            stamp += "-" + n(run[-1]["t_s"])
        yield f"{stamp}:{n(max(motors))}-{n(min(motors))}={n(run[0]['motors'])}"


def log_review(inp):
    """MU8. A sustained fault begins at the first of two consecutive high readings."""
    log, windows, sheet, found = _review_columns(inp, extended=True)
    commands = csv.DictReader(StringIO(inp["commands.csv"]))
    start = next(float(c["t_s"]) for c in commands if c["command"] == "START")
    for row in log:
        motors = tuple(v for k, v in row.items() if k.startswith("motor_"))
        row["motors"] = max(motors) - min(motors)
        row["motor_values"] = motors

    for key, limit, label in (("rate_rms_dps", 60, "BAD_TUNING"), ("motors", 7, "WEAK_MOTOR")):
        # Mark both samples, including pairs split across window boundaries.
        lines = sheet[key] = []
        onset = {}
        for i, (a, b) in enumerate(pairwise(log)):
            if min(a[key], b[key]) > limit:
                onset[i] = onset[i + 1] = onset.get(i, i)

        def reading(i):
            return f"second {n(log[i]['t_s'])} has {n(log[i][key])}"

        offset = 0
        for left, samples in windows.items():
            span = f"{left}-{min(left + 9, int(log[-1]['t_s']))}"
            if key == "motors":
                values = " ".join(_motor_readings(samples))
            else:
                values = " ".join(n(v) for v, _ in groupby(samples, key=lambda q: q[key]))
            line = f"{span} values {values}, limit {limit} twice: "
            hit = next((onset[i] for i in range(offset, offset + len(samples)) if i in onset), None)
            offset += len(samples)
            if hit is None:
                lines.append(line + "ok")
                continue
            before = reading(hit - 1) + ", " if hit else ""
            pair = f"{reading(hit)}, {reading(hit + 1)}"
            lines.append(line + "BROKEN, " + before + pair)
            if label not in found:
                found[label] = log[hit]["t_s"], f"{key} {pair}"

    broken = {label: f"{label} from second {n(t)}" for label, (t, _) in found.items()}
    if "BAD_TUNING" in found:
        high, evidence = found["BAD_TUNING"]
        broken["BAD_TUNING"] = f"BAD_TUNING high from second {n(high)}, caused since START {n(start)}"
        found["BAD_TUNING"] = start, f"{evidence}, START {n(start)}"
    ordered = sorted(found, key=lambda label: found[label][0])
    sheet["broken"] = [broken[label] for label in ordered]
    # Direct events outrank the dynamics they provoke. Oscillation can also load the motors.
    priority = ["LINK_LOSS", "GPS_LOSS", "GPS_GLITCH", "BATTERY_DROP", "AIRSPACE_CHANGE",
                "BAD_TUNING", "WEAK_MOTOR"]
    label = next((k for k in priority if k in found), "NOMINAL")
    second, evidence = found.get(label, (None, "Every window and command ok"))
    return dict(sheet=sheet, evidence=evidence, label=label, time_s=second)
