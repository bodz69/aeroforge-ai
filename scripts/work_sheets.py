"""Offline MU7 work sheets for examples and grading. Never used by the live pipeline."""

import csv
import math
import re
from io import StringIO
from itertools import pairwise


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


def two(a, c, d, e, sign="+", k=2):
    """a*c + d*e with both products written out."""
    p, q = r(a * c, k), r(d * e, k)
    v = r(p + q if sign == "+" else p - q, k)
    return v, f"{n(a, k)}*{b(c, k)} {sign} {b(d, k)}*{b(e, k)} = {n(p, k)} {sign} {b(q, k)} = {n(v, k)}"


def root(p, q):
    v = r(math.sqrt(p + q))
    return v, f"sqrt({n(p)} {'-' if q < 0 else '+'} {n(abs(q))}) = sqrt({n(p + q)}) = {n(v)}"


def length(x, y):
    """The root of two squares, the squares written out."""
    return root(r(x * x), r(y * y))


def div(a, c, k=2):
    return r(a / c, k), f"{n(a)}/{b(c)} = {n(a / c, k)}"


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


def square(x, y):
    """d^2 as it stands under the root of the leg."""
    return r(r(x * x) + r(y * y))


def circle(a, x, y, d, z):
    """Does the circle z block the leg that starts at a with the components x, y and the length d?"""
    c, need, D = point(z), r(z["radius_m"] + 2), square(x, y)
    p, ps = sub(c[0], a[0])
    q, qs = sub(c[1], a[1])
    along, als = two(p, x, q, y)
    s = f"leg N {n(x)}, E {n(y)}, d {n(d)}, D {n(D)}. need {n(z['radius_m'])} + 2 = {n(need)}. centre N {ps}, E {qs}, along {als}, "
    if not 0 < along < D:
        return False, along, 0, s + ("not above 0" if along <= 0 else f"not below {n(D)}") + ": CLEAR"
    side, sis = two(p, y, q, x, "-")
    off, os = div(abs(side), d)
    hit = off < need
    return hit, along, side, s + f"between 0 and {n(D)}, side {sis}, off {os}, " + (f"below {n(need)}: BLOCKING" if hit else f"not below {n(need)}: CLEAR")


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
    L = min(m, r(d - m))
    s = [f"centre {at(c)}, radius {n(z['radius_m'])}, flight N {n(x)}, E {n(y)}, d {n(d)}, along {n(along)}, side {n(side)}"]
    first = f"m = {n(along)}/{n(d)} = {n(m)}, {n(d)} - {n(m)} = {n(d - m)}, L = {n(L)}, R = {n(z['radius_m'])} + 3 = {n(R)}"
    if L <= R:
        return None, [*s, first + ", L is not above R: no detour"]
    q, qs = root(r(L * L), -r(R * R))
    k = r(r(R * L) / q)
    s.append(f"{first}, q = sqrt({n(L)}*{n(L)} - {n(R)}*{n(R)}) = {qs}, k = {n(R)}*{n(L)}/{n(q)} = {n(R * L)}/{n(q)} = {n(k)}")
    u, v = r(x / d, 3), r(y / d, 3)
    neg = (side < 0) != flip
    (N, ns), (E, es) = shift(c[0], k, v, not neg), shift(c[1], k, u, neg)
    why = ("the other side" if flip else "side is negative" if side < 0 else "side is not negative")
    s.append(f"uN = {n(x)}/{n(d)} = {n(u, 3)}, uE = {n(y)}/{n(d)} = {n(v, 3)}, {why}: bend N = {ns}, bend E = {es}")
    return (N, E), s


def reroute(q):
    """q as the model sees it: numbers with one decimal, the last zone is the new one."""
    here, zones = (q["north_m"], q["east_m"]), q["zones"]
    new = zones[-1]
    need = r(new["radius_m"] + 2)
    sheet = {"kept": [f"new zone, centre {at(point(new))}, need {n(new['radius_m'])} + 2 = {n(need)}"]}
    kept = []
    for i, w in enumerate(q["waypoints"], 1):
        x, xs = sub(w["north_m"], new["north_m"])
        y, ys = sub(w["east_m"], new["east_m"])
        d, ds = length(x, y)
        keep = d >= need
        sheet["kept"].append(f"waypoint {i} {at(point(w))}: N {xs}, E {ys}, {ds}, {'not below' if keep else 'below'} {n(need)}: {'KEEP' if keep else 'DROP'}")
        if keep:
            kept.append((f"waypoint {i}", point(w)))
    keys = ("kept", "legs", "zones", "bends", "decision", "route")
    sheet |= {"legs": [], "zones": [], "bends": [], "decision": "", "route": []}
    if not kept:
        sheet["decision"] = "RTL, no waypoint is kept"
        return {k: sheet[k] for k in keys}, {"command": "RTL", "waypoints": []}
    stops = [("UAV", here), *kept, ("home", (0, 0))]
    route, why = [], ""
    for (an, a), (cn, c) in pairwise(stops):
        x, y, d, s = leg(a, c)
        sheet["legs"].append(f"{an} to {cn}: {s}")
        hits = []
        for i, z in enumerate(zones, 1):
            hit, along, side, line = circle(a, x, y, d, z) if d else (False, 0, 0, "CLEAR")
            sheet["zones"].append(f"{an} to {cn}, zone {i}: {line}")
            if hit:
                hits.append((along, side, i, z))
        if hits:
            along, side, i, z = min(hits, key=lambda h: h[0])
            for flip in (False, True):
                B, lines = bend(x, y, d, along, side, z, flip)
                sheet["bends"] += [f"{an} to {cn} around zone {i}: {line}" for line in lines]
                if B is None:
                    why = f"no detour from {an} to {cn}"
                    break
                bad = None
                for (pn, p), (tn, t) in ((("start", a), ("bend", B)), (("bend", B), ("end", c))):
                    x1, y1, d1, s1 = leg(p, t)
                    sheet["bends"].append(f"{pn} to {tn}: {s1}")
                    for j, other in enumerate(zones, 1):
                        hit, *_, line = circle(p, x1, y1, d1, other)
                        sheet["bends"].append(f"zone {j}: {line}")
                        bad = bad or (j if hit else None)
                    if bad:
                        break
                if not bad and max(map(abs, B)) <= 200:
                    route.append((f"bend {at(B)}", B))
                    why = ""
                    break
                why = f"both sides of zone {i} are blocked"
            if why:
                break
        if cn != "home":
            route.append((f"{cn} {at(c)}", c))
    if not why and len(route) > 5:
        why = f"{len(route)} points are more than 5"
    if why:
        sheet["decision"] = f"RTL, {why}"
        return {k: sheet[k] for k in keys}, {"command": "RTL", "waypoints": []}
    sheet["decision"] = "REROUTE"
    sheet["route"] = [s for s, _ in route]
    return {k: sheet[k] for k in keys}, {"command": "REROUTE", "waypoints": rows([p for _, p in route])}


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
        directions.append(f"{turn} 90 degrees, next side {side} m: {at((u*side, w*side))}, automatic last side home")
        dest = (x*a + u*side, y*a + w*side)
    limits, broken = [], []

    def check(name, left, right):
        room, line = sub(left, right)
        limits.append(f"{name}: {line}, {'broken' if room < 0 else 'OK'}")
        if room < 0:
            broken.append(name)

    check("minimum altitude", h, 2)
    check("maximum altitude", 30, h)
    check("minimum speed", v, 1)
    check("maximum speed", 10, v)
    check("N magnitude", 200, abs(dest[0]))
    check("E magnitude", 200, abs(dest[1]))
    d, line = length(*dest)
    limits.append(f"farthest {at(dest)}, distance {line}")
    check("home distance", 250, d)
    if not shape:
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
    log = [{k: float(v) for k, v in row.items() if k != "mode"}
           for row in csv.DictReader(StringIO(inp["vehicle_log.csv"]))]
    sheet, findings = {}, []

    def inspect(field, values, limit, label, minimum=False):
        # Keep all breaches in log order. Only the first one determines onset.
        lines = sheet[field] = []
        if not values:
            lines.append("No later sample: stop")
            return
        checked = []
        for t, value, detail in values:
            room, line = sub(value, limit) if minimum else sub(limit, value)
            checked.append((room, t, f"limit {n(limit)}, {detail} at second {n(t)}, room {line}"))
        for room, t, line in checked:
            if room < 0:
                lines.append(f"{line}: {label}")
                findings.append((label, t, line))
        if not lines:
            lines.append(min(checked, key=lambda x: x[0])[2] + ": OK")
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
        sheet["commands"] = [evidence + ": AIRSPACE_CHANGE, stop"]
    else:
        sheet["commands"] = ["No later SET_ZONES: stop"]
    label, second, evidence = findings[0] if findings else ("NOMINAL", 0, "All checks OK. No later SET_ZONES.")
    return dict(sheet=sheet, evidence=evidence, label=label, time_s=second)


def log_review(inp):
    """MU8e practice only. Use just the printed columns, never the incident record."""
    a = flight_review(inp)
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
