"""Offline MU7 work sheets for examples and grading. Never used by the live pipeline."""

import csv
import math
import re
from io import StringIO
from itertools import groupby, pairwise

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


def bend(x, y, d, along, side, z, flip=False):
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
    if room <= 0:
        return None, [first + ", not positive: no detour"]
    q, qs = root(r(L * L), -r(R * R))
    k = r(r(R * L) / q)
    s = [f"{first}, positive: q = sqrt({n(L)}*{n(L)} - {n(R)}*{n(R)}) = {qs}, "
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
                B, lines = bend(x, y, d, along, side, zones[i - 1], flip)
                sheet["bends"].extend(lines)
                if B is None:
                    why = f"no detour from {an} to {cn}"
                    break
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


def flight_review(inp):
    """MU7 v2. Inspect the printed samples, including the tail of the last window."""
    log = [{k: float(v) for k, v in row.items() if k != "mode"}
           for row in csv.DictReader(StringIO(inp["vehicle_log.csv"]))]
    windows, found = {}, {}
    for q in log:
        t = q["t_s"]
        start = 10 * max(0, (math.ceil(t) - 1) // 10) + 1
        if q is log[-1] and not t.is_integer() and windows:
            start = next(reversed(windows))
        windows.setdefault(start, []).append(q)

    def result(field, label, hit):
        if hit is None:
            return "ok"
        when = hit["t_s"]
        found.setdefault(label, (when, f"{field} {n(hit[field])} at second {n(when)}"))
        last = max((q for q in log if q["t_s"] < when), key=lambda q: q["t_s"], default=None)
        before = f"second {n(last['t_s'])} has {n(last[field])}, " if last else ""
        return f"BROKEN, {before}second {n(when)} has {n(hit[field])}"

    sheet = {key: [] for key in ("link_age_s", "sats", "gps_error_m", "battery_pct", "commands")}
    before = log[0]
    for start, rows in windows.items():
        span = f"{start}-{min(start + 9, int(log[-1]['t_s']))}"
        for key, limit, bad, label in (("link_age_s", 1.5, lambda v: v > 1.5, "LINK_LOSS"),
                                       ("sats", 6, lambda v: v < 6, "GPS_LOSS"),
                                       ("gps_error_m", 10, lambda v: v > 10, "GPS_GLITCH")):
            samples = rows[1:] if key == "sats" and rows[0] is log[0] else rows
            if not samples:
                sheet[key].append(f"{span} startup only, ok")
                continue
            word, extreme = ("lowest", min) if key == "sats" else ("highest", max)
            top = extreme(q[key] for q in samples)
            hit = next((q for q in samples if bad(q[key])), None)
            values = [n(q[key]) for q in samples]
            if key != "gps_error_m":
                values = [v for v, _ in groupby(values)]
            sheet[key].append(f"{span} values {' '.join(values)}, "
                              f"{word} {n(top)}, limit {n(limit)}: " + result(key, label, hit))
        hit = next((q for p, q in pairwise([before, *rows]) if p["battery_pct"] - q["battery_pct"] > 5), None)
        sheet["battery_pct"].append(f"{span} from {n(before['battery_pct'])} to {n(rows[-1]['battery_pct'])}: "
                                    + result("battery_pct", "BATTERY_DROP", hit))
        before = rows[-1]
    for row in csv.DictReader(StringIO(inp["commands.csv"])):
        t, command = float(row["t_s"]), row["command"]
        changed = command == "SET_ZONES" and t > 0
        if changed:
            found.setdefault("AIRSPACE_CHANGE", (t, f"SET_ZONES at second {n(t)}"))
        zones = command == "SET_ZONES"
        sheet["commands"].append(f"{n(t)} {command}: " + ("later than 0, BROKEN, zones changed in flight" if changed
                                                         else "at 0, known zones, ok" if zones else "ok"))
    sheet["broken"] = [f"{label} from second {n(t)}" for label, (t, _) in found.items()]
    label, (second, evidence) = min(found.items(), key=lambda item: item[1][0],
                                    default=("NOMINAL", (0, "every window ok")))
    return dict(sheet=sheet, evidence=evidence, label=label, time_s=second)


def _flight_review_v1(inp):
    """Keep the original worksheet for MU8e log_review."""
    log = [{k: float(v) for k, v in row.items() if k != "mode"}
           for row in csv.DictReader(StringIO(inp["vehicle_log.csv"]))]
    sheet, findings = {}, []

    def inspect(field, values, limit, label, minimum=False):
        # Keep all breaches in log order. Only the first one determines onset.
        lines = sheet[field] = []
        if not values:
            lines.append("No later sample: stop")
            return
        worst = None
        for t, value, detail in values:
            room, line = sub(value, limit) if minimum else sub(limit, value)
            evidence = f"limit {n(limit)}, {detail} at second {n(t)}, room {line}"
            if room < 0:
                lines.append(f"{evidence}, negative: {label}")
                findings.append((label, t, evidence))
            elif worst is None or sub(room, worst[0])[0] < 0:
                worst = room, evidence
        if not lines:
            lines.append(worst[1] + ", not negative: OK")
        lines[-1] += ", stop"

    for field, limit, label in (("link_age_s", 1.5, "LINK_LOSS"), ("sats", 6, "GPS_LOSS"),
                                ("gps_error_m", 10, "GPS_GLITCH")):
        samples = log[1:] if field == "sats" else log
        inspect(field, [(q["t_s"], q[field], f"{field} {n(q[field])}") for q in samples],
                limit, label, field == "sats")
    falls = []
    for a, c in pairwise(log):
        fall, line = sub(a["battery_pct"], c["battery_pct"])
        falls.append((c["t_s"], fall, f"fall {line}"))
    inspect("battery_pct", falls, 5, "BATTERY_DROP")
    changes = [float(q["t_s"]) for q in csv.DictReader(StringIO(inp["commands.csv"]))
               if q["command"] == "SET_ZONES" and float(q["t_s"]) > 0]
    if changes:
        evidence = f"SET_ZONES at second {n(changes[0])}"
        findings.append(("AIRSPACE_CHANGE", changes[0], evidence))
        sheet["commands"] = [f"{evidence}, room {sub(0, len(changes))[1]}, negative: AIRSPACE_CHANGE, stop"]
    else:
        sheet["commands"] = ["No later SET_ZONES, room 0 - 0 = 0, not negative: OK, stop"]
    label, second, evidence = findings[0] if findings else ("NOMINAL", 0, "All checks OK. No later SET_ZONES.")
    return dict(sheet=sheet, evidence=evidence, label=label, time_s=second)


def log_review(inp):
    """MU8e practice only. Use just the printed columns, never the incident record."""
    a = _flight_review_v1(inp)
    sheet = a["sheet"]
    commands = list(csv.DictReader(StringIO(inp["commands.csv"])))
    updates = [float(c["t_s"]) for c in commands if c["command"] == "SET_ZONES" and float(c["t_s"])]
    t = updates[0] if updates else 0
    count = len(updates)
    sheet["commands"] = [f"limit 0, later SET_ZONES {count} at second {n(t)}, room {sub(0,count)[1]}, stop"]
    rows = list(csv.DictReader(StringIO(inp["vehicle_log.csv"])))
    rates, spreads = [], []
    for row in rows:
        t = float(row["t_s"])
        rates.append((t, float(row["rate_rms_dps"]), row["rate_rms_dps"]))
        motors = [int(v) for k,v in row.items() if k.startswith("motor_")]
        gap, line = sub(max(motors), min(motors))
        spreads.append((t, gap, line))
    for field, values, limit, label in (("rate_rms_dps", rates, 60, "BAD_TUNING"),
                                        ("motors", spreads, 7, "WEAK_MOTOR")):
        pairs = list(pairwise(values))
        pair = next((p for p in pairs if min(p[0][1],p[1][1]) > limit),
                    max(pairs, key=lambda p: min(p[0][1],p[1][1])))
        lines = sheet[field] = []
        for second,value,detail in pair:
            lines.append(f"limit {limit}, {field} {detail} at second {n(second)}, room {sub(limit,value)[1]}")
        broken = all(value > limit for _,value,_ in pair)
        lines[-1] += (f": {label}" if broken else ": OK") + ", stop"
        if broken and a["label"] == "NOMINAL":
            onset = pair[0][0] if field == "motors" else next(float(c["t_s"]) for c in commands if c["command"]=="START")
            a.update(label=label,time_s=onset,evidence=" ".join(lines))
    if a["label"] == "NOMINAL":
        a.update(time_s=None,evidence=sheet["link_age_s"][0]+" All checks clear.")
    return a
