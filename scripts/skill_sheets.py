"""Fill in the work sheets of answer format v3 line by line, the way the model is asked to write them.

contracts/roles/v3 tells the model how to compute: one required field per step and every operation with both of its numbers.
This program writes these lines for a task and rounds every number as it is written. It has two uses:

* The answers that follow from the rounded lines are graded on fresh rows of split `train`. A wrong answer here would be a
  mistake of the method, not of the model.
* scripts/roles_v3.py takes single filled sheets as the worked examples of the instructions, so that no example can contain a
  wrong number.

It never runs while the model solves a task.

Usage: skill_sheets.py [DRAWS], 32 rows per family in each draw
"""

import csv
import math
import sys
from collections import Counter
from io import StringIO
from itertools import pairwise, permutations

from aeroforge.research.grader import grade as grade_plan
from aeroforge.skills.registry import get

SEED = 910000
HOME = (0.0, 0.0)


# Numbers as they are written ---------------------------------------------------------------------------------------------

def show(x, k=2):
    """At most k decimals, no trailing zeros."""
    text = f"{x:.{k}f}".rstrip("0").rstrip(".") if k else f"{x:.0f}"
    return "0" if text == "-0" else text


def rounded(x, k=2):
    return float(show(x, k))


def inner(x, k=2):
    """A number inside an operation: negative ones in brackets."""
    text = show(x, k)
    return f"({text})" if text[0] == "-" else text


def minus(a, b, k=2):
    return rounded(a - b, k), f"{show(a, k)} - {inner(b, k)} = {show(a - b, k)}"


def over(a, b):
    return rounded(a / b), f"{show(a)}/{inner(b)} = {show(a / b)}"


def two_products(a, b, c, d, sign="+"):
    """a*b + c*d or a*b - c*d."""
    p, q = rounded(a * b), rounded(c * d)
    value = rounded(p + q if sign == "+" else p - q)
    text = f"{show(a)}*{inner(b)} {sign} {inner(c)}*{inner(d)} = {show(p)} {sign} {inner(q)} = {show(value)}"
    return value, text


def root(p, q):
    value = rounded(math.sqrt(p + q))
    return value, f"sqrt({show(p)} {'-' if q < 0 else '+'} {show(abs(q))}) = sqrt({show(p + q)}) = {show(value)}"


def length(x, y):
    return root(rounded(x * x), rounded(y * y))


def moved(start, k, u, back):
    """start - k*u or start + k*u."""
    way, sign = rounded(k * u), "-" if back else "+"
    value = rounded(start - way if back else start + way)
    return value, f"{show(start)} {sign} {show(k)}*{inner(u, 3)} = {show(start)} {sign} {inner(way)} = {show(value)}"


def point(row):
    return rounded(row["north_m"]), rounded(row["east_m"])


def as_rows(points):
    return [{"north_m": n, "east_m": e} for n, e in points]


def at(p):
    return f"N={show(p[0])} E={show(p[1])}"


# Flights, circles and bends, shared by charge, preflight and delivery_route -----------------------------------------------

def leg(a, b):
    (n, ns), (e, es) = minus(b[0], a[0]), minus(b[1], a[1])
    d, ds = length(n, e)
    return n, e, d, f"N {ns}, E {es}, d = {ds}"


def squared(n, e):
    """The square of a length, as it stands under its root."""
    return rounded(rounded(n * n) + rounded(e * e))


def flight(a, b, wind, air):
    """Components, length, wind along the track and r, the root that gives the ground speed."""
    n, e, d, text = leg(a, b)
    w, ws = two_products(wind[0], n, wind[1], e)
    along, als = over(w, d) if d else (0, "0")
    r, rs = root(air, rounded(along * along))
    return n, e, d, along, r, f"{text}, wind {ws}, a = {als}, r = {rs}"


def one_way(a, b, wind, air):
    n, e, d, along, r, text = flight(a, b, wind, air)
    g = rounded(r + along)
    t = rounded(d / g)
    return n, e, d, t, f"{text}, g = {show(r)} + {inner(along)} = {show(g)}, t = {show(d)}/{show(g)} = {show(t)}"


def there_and_back(d, along, r):
    """Seconds of a flight in both directions with the 2.68 s that every flight costs."""
    if not d:
        return 0, 0, "same place"
    there, back = rounded(r + along), rounded(r - along)
    t, u = rounded(d / there), rounded(d / back)
    return rounded(2.68 + t), rounded(2.68 + u), (
        f"there g = {show(r)} + {inner(along)} = {show(there)}, 2.68 + {show(d)}/{show(there)} = 2.68 + {show(t)} = {show(2.68 + t)}, "
        f"back g = {show(r)} - {inner(along)} = {show(back)}, 2.68 + {show(d)}/{show(back)} = 2.68 + {show(u)} = {show(2.68 + u)}")


def circle(a, n, e, d, zone):
    """Does the zone block the leg n, e that starts at a?"""
    centre, need, whole = point(zone), rounded(zone["radius_m"] + 2), squared(n, e)
    (p, ps), (q, qs) = minus(centre[0], a[0]), minus(centre[1], a[1])
    along, als = two_products(p, n, q, e)
    text = (f"leg N {show(n)}, E {show(e)}, d {show(d)}, D {show(whole)}. need {show(zone['radius_m'])} + 2 = {show(need)}. "
            f"centre N {ps}, E {qs}, along {als}, ")
    if along <= 0:
        return False, along, 0, text + "not positive: CLEAR"
    rest, rs = minus(whole, along)
    text += f"positive, D - along {rs}, "
    if rest <= 0:
        return False, along, 0, text + "not positive: CLEAR"
    side, sis = two_products(p, e, q, n, "-")
    off, os = over(abs(side), d)
    room, room_text = minus(off, need)
    return room < 0, along, side, text + f"positive, side {sis}, off {os}, room {room_text}, {'negative: BLOCKING' if room < 0 else 'not negative: CLEAR'}"


def bend(n, e, d, along, side, zone, other_side=False):
    """One bend beside the zone, on the side of the leg that is away from its centre."""
    centre, wide = point(zone), rounded(zone["radius_m"] + 3)
    m = rounded(along / d)
    short = min(m, rounded(d - m))
    lines = [f"centre {at(centre)}, radius {show(zone['radius_m'])}, leg N {show(n)}, E {show(e)}, d {show(d)}, along {show(along)}, side {show(side)}"]
    text = (f"m = {show(along)}/{show(d)} = {show(m)}, {show(d)} - {show(m)} = {show(d - m)}, L = {show(short)}, "
            f"R = {show(zone['radius_m'])} + 3 = {show(wide)}")
    if short <= wide:
        return None, [*lines, f"{text}, L is not above R: no detour"]
    q, qs = root(rounded(short * short), -rounded(wide * wide))
    k = rounded(rounded(wide * short) / q)
    lines.append(f"{text}, q = sqrt({show(short)}*{show(short)} - {show(wide)}*{show(wide)}) = {qs}, "
                 f"k = {show(wide)}*{show(short)}/{show(q)} = {show(wide * short)}/{show(q)} = {show(k)}")
    un, ue = rounded(n / d, 3), rounded(e / d, 3)
    negative = (side < 0) != other_side
    (bn, bns), (be, bes) = moved(centre[0], k, ue, not negative), moved(centre[1], k, un, negative)
    why = "the other side" if other_side else "side is negative" if side < 0 else "side is not negative"
    lines.append(f"uN = {show(n)}/{show(d)} = {show(un, 3)}, uE = {show(e)}/{show(d)} = {show(ue, 3)}, {why}: bend N = {bns}, bend E = {bes}")
    return (bn, be), lines


def power(uav, kg):
    """Wh of one second with this payload."""
    load = rounded(1 + kg / uav["mass_kg"], 3)
    half = rounded(math.sqrt(load), 3)
    factor = rounded(load * half, 3)
    watts = rounded(uav["power_w"] * factor)
    per_second = rounded(watts / 3600, 5)
    return per_second, [
        f"1 + {show(kg)}/{show(uav['mass_kg'])} = {show(load, 3)}", f"sqrt({show(load, 3)}) = {show(half, 3)}",
        f"{show(load, 3)}*{show(half, 3)} = {show(factor, 3)}", f"P = {show(uav['power_w'])}*{show(factor, 3)} = {show(watts)}",
        f"p = {show(watts)}/3600 = {show(per_second, 5)}"]


def across(uav, wind):
    """W, the square of the airspeed without the squares of the wind."""
    v = uav["cruise_airspeed_mps"]
    value = rounded(v * v - wind[0] ** 2 - wind[1] ** 2)
    return value, (f"W = {show(v)}*{show(v)} - {inner(wind[0])}*{inner(wind[0])} - {inner(wind[1])}*{inner(wind[1])} = "
                   f"{show(v * v)} - {show(wind[0] ** 2)} - {show(wind[1] ** 2)} = {show(value)}")


# One function per skill: task -> (sheet, answer) ---------------------------------------------------------------------------

def geofence(inputs):
    target, alt, speed = point(inputs["target"]), inputs["takeoff_alt_m"], inputs["cruise_speed_mps"]
    n2, e2 = rounded(target[0] ** 2), rounded(target[1] ** 2)
    whole = rounded(n2 + e2)
    d = rounded(math.sqrt(whole))
    room = [("north", 200, abs(target[0])), ("east", 200, abs(target[1])), ("distance", 250, d), ("altitude", 30, alt), ("altitude", alt, 2),
            ("speed", 10, speed), ("speed", speed, 1)]
    broken = [name for name, a, b in room if a < b]
    zones, found, inside = [], [], False
    for i, zone in enumerate(inputs["zones"], 1):
        centre, radius = point(zone), zone["radius_m"]
        (x, xs), (y, ys) = minus(centre[0], target[0]), minus(centre[1], target[1])
        away, ls = length(x, y)
        text = f"zone {i}, centre {at(centre)}, radius {show(radius)}, need {show(radius)} + 2 = {show(radius + 2)}. To the target N {xs}, E {ys}, {ls}, "
        if away < radius:
            zones.append(text + f"below {show(radius)}: TARGET INSIDE")
            inside = True
            continue
        along, als = two_products(centre[0], target[0], centre[1], target[1])
        side, sis = two_products(centre[0], target[1], centre[1], target[0], "-")
        text += f"not below {show(radius)}: outside. Along {als}, "
        if along <= 0:
            clear, cs = length(*centre)
            text += f"not positive: behind home, clearance {cs}. "
        elif along >= whole:
            clear = away
            text += f"positive, D - along {minus(whole, along)[1]}, not positive: beyond the target, clearance {show(away)}. "
        else:
            clear, cs = over(abs(side), d)
            text += f"positive, D - along {minus(whole, along)[1]}, positive: beside the line. Side {sis}, clearance {cs}. "
        lack, lacks = minus(radius + 2, clear)
        found.append((lack, i, side, centre, radius + 2, 0 < along < whole))
        zones.append(text + f"Lack {lacks}: {'TOO CLOSE' if lack > 0 else 'OK'}")
    sheet = {
        "distance": [f"{inner(target[0])}*{inner(target[0])} = {show(n2)}", f"{inner(target[1])}*{inner(target[1])} = {show(e2)}",
                     f"D = {show(n2)} + {show(e2)} = {show(whole)}", f"d = sqrt({show(whole)}) = {show(d)}"],
        "limits": [f"{name} {minus(a, b)[1]}" for name, a, b in room] + ["BROKEN: " + ", ".join(broken) if broken else "OK"],
        "zones": zones, "decision": "", "shift": [], "check": []}
    answer = {"feasible": False, "takeoff_alt_m": alt, "cruise_speed_mps": speed, "waypoints": []}
    near = [zone for zone in found if zone[0] > 0]
    if broken or inside:
        sheet["decision"] = "INFEASIBLE, " + (f"the limit for {broken[0]} is broken" if broken else "the target is inside a zone")
    elif not near:
        sheet["decision"] = "CLEAR, the target is the only waypoint"
        answer.update(feasible=True, waypoints=as_rows([target]))
    else:
        sheet["decision"] = f"SHIFT, because {' and '.join(f'zone {zone[1]}' for zone in near)} {'is' if len(near) == 1 else 'are'} TOO CLOSE"
        _, i, side, *_ = max(near)
        up = side > 0
        a1, a2 = rounded(1.9 * target[1]), rounded(1.9 * target[0])
        s1, s2 = rounded(a1 / d), rounded(a2 / d)
        new = rounded(target[0] - s1 if up else target[0] + s1), rounded(target[1] + s2 if up else target[1] - s2)
        sheet["shift"] = [
            f"zone {i} lacks most, its side is {'positive: N gets smaller, E gets larger' if up else 'negative: N gets larger, E gets smaller'}",
            f"1.9*{inner(target[1])} = {show(a1)}, {show(a1)}/{show(d)} = {show(s1)}, N = {show(target[0])} {'-' if up else '+'} {inner(s1)} = {show(new[0])}",
            f"1.9*{inner(target[0])} = {show(a2)}, {show(a2)}/{show(d)} = {show(s2)}, E = {show(target[1])} {'+' if up else '-'} {inner(s2)} = {show(new[1])}"]
        fits = True
        for _, i, _, centre, need, beside in found:
            if beside:
                side, sis = two_products(centre[0], new[1], centre[1], new[0], "-")
                clear, cs = over(abs(side), d)
                text = f"zone {i}: {sis}, {cs}, "
            else:
                clear, cs = length(rounded(centre[0] - new[0]), rounded(centre[1] - new[1]))
                text = f"zone {i}: distance from its centre to the new waypoint {cs}, "
            lack, lacks = minus(need, clear)
            fits &= lack <= 0
            sheet["check"].append(text + f"lack {lacks}: {'OK' if lack <= 0 else 'TOO CLOSE'}")
        if fits:
            answer.update(feasible=True, waypoints=as_rows([new]))
    return sheet, answer


def charge(inputs):
    uav, wind = inputs["uav"], (inputs["wind"]["north_mps"], inputs["wind"]["east_mps"])
    here = point(uav)
    per_second, constants = power(uav, uav["payload_kg"])
    air, text = across(uav, wind)
    table, flights = {}, []
    for station in inputs["stations"]:
        if station["available"]:
            n, e, d, t, line = one_way(here, point(station), wind, air)
            table[station["id"]] = (t, n, e, d, point(station))
            flights.append(f"{station['id']}: {line}")
    order = sorted(table, key=lambda k: table[k][0])
    zones, blocked, options, detours = [], [], [], []
    for k in order:
        t, n, e, d, goal = table[k]
        hits = []
        for i, zone in enumerate(inputs["zones"], 1):
            hit, along, side, line = circle(here, n, e, d, zone)
            zones.append(f"{k}, zone {i}: {line}")
            if hit:
                hits.append((along, i, side, zone))
        if not hits:
            zones.append(f"{k} is free: stop")
            options.append((t, k, [goal]))
            break
        zones.append(f"{k} is blocked: detour, and check the next station")
        blocked.append((k, min(hits, key=lambda hit: hit[:2])))
    for k, (along, i, side, zone) in blocked:
        _, n, e, d, goal = table[k]
        for other_side in (False, True):
            corner, lines = bend(n, e, d, along, side, zone, other_side)
            detours += [f"{k} around zone {i}: {line}" for line in lines]
            if corner is None:
                break
            n1, e1, d1, t1, first = one_way(here, corner, wind, air)
            n2, e2, d2, t2, second = one_way(corner, goal, wind, air)
            detours += [f"UAV to bend: {first}", f"bend to {k}: {second}"]
            others = [j for j, z in enumerate(inputs["zones"], 1) if j != i and (circle(here, n1, e1, d1, z)[0] or circle(corner, n2, e2, d2, z)[0])]
            if others or max(map(abs, corner)) > 200:
                detours.append(f"zone {others[0]} blocks this way" if others else "the bend is more than 200 m away")
                continue
            detours.append(f"{k} by detour: {show(t1)} + {show(t2)} = {show(t1 + t2)}")
            options.append((rounded(t1 + t2), k, [corner, goal]))
            break
    sheet = {"goal": "NONE", "constants": [*constants, text], "flights": flights,
             "order": ", ".join(f"{k} {show(table[k][0])}" for k in order) or "no station available", "zones": zones, "detours": detours,
             "winner": "no station can be reached", "result": ["LAND_NOW"]}
    land = {"decision": "LAND_NOW", "station_id": None, "waypoints": [], "est_energy_wh": 0, "est_arrival_soc_pct": 0}
    if not options:
        return sheet, land
    best = min(options)
    names = {id(o): f"{o[1]} {'straight' if len(o[2]) == 1 else 'by detour'}" for o in options}
    sheet["winner"] = ", ".join(f"{names[id(o)]} {show(o[0])}" for o in options) + f": {names[id(best)]} wins"
    t, k, way = best
    seconds = rounded(t + uav["alt_m"])
    energy = rounded(per_second * seconds)
    used = rounded(100 * energy / uav["battery_wh"])
    arrival = rounded(uav["soc_pct"] - used)
    room = rounded(arrival - uav["reserve_pct"])
    sheet["result"] = [
        f"{show(t)} + {show(uav['alt_m'])} = {show(seconds)} s", f"E = {show(per_second, 5)}*{show(seconds)} = {show(energy)} Wh",
        f"100*{show(energy)}/{show(uav['battery_wh'])} = {show(used)} %", f"arrival {show(uav['soc_pct'])} - {show(used)} = {show(arrival)} %",
        f"{show(arrival)} - {show(uav['reserve_pct'])} = {show(room)}, " + ("negative: LAND_NOW" if room < 0 else "not negative: GO_TO_STATION")]
    if room < 0:
        return sheet, land
    return sheet, {"decision": "GO_TO_STATION", "station_id": k, "waypoints": as_rows(way), "est_energy_wh": energy, "est_arrival_soc_pct": arrival}


def preflight(inputs):
    mission, now, vehicle = inputs["mission"], inputs["conditions"], inputs["vehicle"]
    stops = [("home", HOME), *((str(i), point(w)) for i, w in enumerate(mission["waypoints"], 1)), ("home", HOME)]
    legs = [(f"{a} to {b}", a, p, b, q, *leg(p, q)) for (a, p), (b, q) in pairwise(stops)]
    alt, speed = mission["takeoff_alt_m"], mission["cruise_speed_mps"]
    way = rounded(sum(one[7] for one in legs))
    fly, up = rounded(way / speed), rounded(1.5 * alt)
    seconds = rounded(fly + up + 20)
    calm = rounded(vehicle["power_w"] * seconds / 3600)
    gain = rounded(1 + now["wind_mps"] / 10)
    energy = rounded(calm * gain)
    full = rounded(vehicle["battery_wh"] * now["battery_pct"] / 100)
    part = rounded(1 - vehicle["reserve_pct"] / 100)
    have = rounded(full * part)
    reasons, limits, zones = [], [], []
    for name, a, b, reason in (("gust", vehicle["max_wind_mps"], now["gust_mps"], "WIND_HIGH"), ("energy", have, energy, "BATTERY_LOW"),
                               ("satellites", now["sats"], vehicle["min_sats"], "GPS_WEAK"), ("altitude", vehicle["max_alt_m"], alt, "ALTITUDE_LIMIT")):
        room, text = minus(a, b)
        limits.append(f"{name} {text}: {reason if room < 0 else 'OK'}")
        if room < 0:
            reasons.append(reason)
    inside = False
    for i, zone in enumerate(inputs["zones"], 1):
        centre, radius = point(zone), zone["radius_m"]
        for name, a, p, b, q, n, e, d, _ in legs:
            whole = squared(n, e)
            (x, xs), (y, ys) = minus(centre[0], p[0]), minus(centre[1], p[1])
            along, als = two_products(x, n, y, e)
            text = f"zone {i}, {name}: leg N {show(n)}, E {show(e)}, d {show(d)}, D {show(whole)}. centre N {xs}, E {ys}, along {als}, "
            if along <= 0:
                off, os = length(x, y)
                text += f"not positive: distance to {a} {os}, "
            elif along >= whole:
                (h, hs), (k, ks) = minus(centre[0], q[0]), minus(centre[1], q[1])
                off, os = length(h, k)
                text += f"positive, D - along {minus(whole, along)[1]}, not positive: distance to {b} N {hs}, E {ks}, {os}, "
            else:
                side, sis = two_products(x, e, y, n, "-")
                off, os = over(abs(side), d)
                text += f"positive, D - along {minus(whole, along)[1]}, positive: side {sis}, distance {os}, "
            room, room_text = minus(off, radius)
            inside |= room <= 0
            zones.append(text + f"room {room_text}: " + ("NO_FLY_ZONE" if room <= 0 else "OK"))
    if inside:
        reasons.append("NO_FLY_ZONE")
    sheet = {
        "legs": [f"{one[0]}: {one[8]}" for one in legs],
        "time": [f"H = {' + '.join(show(one[7]) for one in legs)} = {show(way)}", f"{show(way)}/{show(speed)} = {show(fly)}", f"1.5*{show(alt)} = {show(up)}",
                 f"T = {show(fly)} + {show(up)} + 20 = {show(seconds)} s"],
        "energy": [f"{show(vehicle['power_w'])}*{show(seconds)}/3600 = {show(vehicle['power_w'] * seconds)}/3600 = {show(calm)}",
                   f"1 + {show(now['wind_mps'])}/10 = {show(gain)}", f"E = {show(calm)}*{show(gain)} = {show(energy)} Wh",
                   f"{show(vehicle['battery_wh'])}*{show(now['battery_pct'])}/100 = {show(full)}", f"1 - {show(vehicle['reserve_pct'])}/100 = {show(part)}",
                   f"available {show(full)}*{show(part)} = {show(have)} Wh"],
        "limits": limits, "zones": zones}
    return sheet, {"decision": "NO_GO" if reasons else "GO", "reasons": reasons, "est_time_s": seconds, "est_energy_wh": energy}


def diagnose(inputs):
    mission, faults, sheet = inputs["mission"], [], {}
    log = [{k: v if k == "mode" else float(v) for k, v in row.items() if v} for row in csv.DictReader(StringIO(inputs["telemetry_csv"]))]
    speed = mission["cruise_speed_mps"]

    def verdict(room, text, fault, second):
        if room < 0:
            faults.append((fault, second))
        return f"{text}: " + (f"{fault} at second {second}" if room < 0 else "OK")

    for field, key, base, fault in (("speed", "speed_mps", speed, "overspeed"), ("altitude", "alt_m", mission["takeoff_alt_m"], "altitude_overshoot")):
        top = max(row[key] for row in log if key in row)
        second = int(next(row["t_s"] for row in log if row.get(key) == top))
        room, text = minus(rounded(base + 3), top)
        sheet[field] = [f"limit {show(base)} + 3 = {show(base + 3)}", f"largest {show(top)} at second {second}", verdict(room, text, fault, second)]
    low = min(row["sats"] for row in log if "sats" in row)
    when = [int(row["t_s"]) for row in log if row.get("sats") == low]
    room, text = minus(low, 6)
    if room < 0 and len(when) < 5:
        room, text = 0, f"{text}, but shorter than 5 seconds"
    sheet["satellites"] = [f"smallest {show(low)}" + (f" from second {when[0]} on, {len(when)} seconds" if low < 6 else ""), verdict(room, text, "gps_loss", when[0])]
    home = next(row for row in log if row["mode"] == "RTL")
    room, text = minus(home["battery_pct"], 15)
    second = int(home["t_s"])
    sheet["battery"] = [f"RTL begins at second {second}", f"battery_pct {show(home['battery_pct'])} at this second", verdict(room, text, "battery_failsafe", second)]
    last = point(log[-1])
    room, text = minus(5, max(map(abs, last)))
    sheet["landing"] = [f"last north_m {show(last[0])}, last east_m {show(last[1])}", verdict(room, text, "landed_away", int(log[-1]["t_s"]))]
    glitch = False
    for field, key in (("jump_north", "north_m"), ("jump_east", "east_m")):
        jump, i = max((rounded(abs(b[key] - a[key])), -i) for i, (a, b) in enumerate(pairwise(log)))
        a, b = log[-i], log[-i + 1]
        room, text = minus(rounded(speed + 3), jump)
        seconds = int(a["t_s"]), int(b["t_s"])
        sheet[field] = [f"limit {show(speed)} + 3 = {show(speed + 3)}",
                        f"largest step {show(jump)}, from {show(a[key])} at second {seconds[0]} to {show(b[key])} at the next second {seconds[0]} + 1 = {seconds[1]}",
                        f"{text}: the same jump" if glitch else verdict(room, text, "gps_glitch", seconds[1])]
        glitch |= room < 0
    sheet["waypoints"] = []
    for i, waypoint in enumerate(map(point, mission["waypoints"]), 1):
        near = min(log, key=lambda row: math.dist((row["north_m"], row["east_m"]), waypoint))
        here, second = point(near), int(near["t_s"])
        (x, xs), (y, ys) = minus(here[0], waypoint[0]), minus(here[1], waypoint[1])
        miss, ms = length(x, y)
        room, text = minus(3, miss)
        after = next((point(row) for row in log if row["t_s"] == second + 1), here)
        text = (f"{i} with {at(waypoint)}: the UAV flies towards it until second {second} with {at(here)} and away from it at second {second + 1} with {at(after)}. "
                f"Closest at second {second}: N {xs}, E {ys}, {ms}, {text}")
        sheet["waypoints"].append(verdict(room, text, "waypoint_missed", second))
    fault, second = faults[0] if faults else ("nominal", None)
    return sheet, {"fault": fault, "time_s": second}


def delivery_route(inputs):
    uav, wind = inputs["uav"], (inputs["wind"]["north_mps"], inputs["wind"]["east_mps"])
    air, text = across(uav, wind)
    pack, reserve, alt, drop = uav["battery_wh"], uav["reserve_pct"], uav["alt_m"], inputs["drop_time_s"]
    spare = rounded(uav["soc_pct"] - reserve)
    usable, full = rounded(pack * spare / 100), rounded(pack * (100 - reserve) / 100)
    kg = {row["id"]: row["payload_kg"] for row in inputs["drops"]}
    places = {"depot": point(inputs["depot"]), **{row["id"]: point(row) for row in inputs["drops"]}}
    names, orders = list(places), list(permutations(kg))
    sheet = {"goal": "NONE", "places": [f"{k} {at(p)}" + (f", {show(kg[k])} kg" if k in kg else "") for k, p in places.items()]
             + [f"station {row['id']} {at(point(row))}" + ("" if row["available"] else ", not available") for row in inputs["stations"]]
             + [f"zone {i} {at(point(row))}, radius {show(row['radius_m'])}" for i, row in enumerate(inputs["zones"], 1)],
             "constants": [text, f"{show(uav['soc_pct'])} - {show(reserve)} = {show(spare)}, usable {show(pack)}*{show(spare)}/100 = {show(usable)} Wh"],
             "payloads": [], "flights": [], "zones": [], "bends": [], "seconds": [], "orders": "", "tours": [], "choice": "", "recharge": [], "result": ""}
    sheet["constants"].append("all parcels " + " + ".join(f"{k} {show(v)}" for k, v in kg.items()) + f" = {show(sum(kg.values()))} kg on board at the start")
    per_second = {}
    for load in sorted({sum(kg[k] for k in order[i:]) for order in orders for i in range(len(order) + 1)}, reverse=True):
        per_second[load], lines = power(uav, load)
        sheet["payloads"].append(f"{show(load)} kg: " + ", ".join(lines))
    time, corners = {}, {}

    def connect(a, b, p, q):
        """Both directions of one flight, around the first zone that blocks it: lines for flights, zones and bends."""
        n, e, d, along, r, line = flight(p, q, wind, air)
        there, back, both = there_and_back(d, along, r)
        flights, zones, bends, via, hits = [f"{a}-{b}: {line}, {both}"], [], [], [], []
        for i, zone in enumerate(inputs["zones"], 1):
            hit, dot, side, line = circle(p, n, e, d, zone) if d else (False, 0, 0, "CLEAR")
            zones.append(f"{a}-{b}, zone {i}: {line}")
            if hit:
                hits.append((dot, i, side, zone))
        if hits:
            dot, i, side, zone = min(hits, key=lambda hit: hit[:2])
            others = [z for j, z in enumerate(inputs["zones"], 1) if j != i]
            there = back = None
            for other_side in (False, True):
                corner, lines = bend(n, e, d, dot, side, zone, other_side)
                bends += [f"{a}-{b} around zone {i}: {line}" for line in lines]
                if corner is None:
                    break
                n1, e1, d1, a1, r1, first = flight(p, corner, wind, air)
                n2, e2, d2, a2, r2, second = flight(corner, q, wind, air)
                if any(circle(p, n1, e1, d1, z)[0] or circle(corner, n2, e2, d2, z)[0] for z in others) or max(map(abs, corner)) > 200:
                    bends.append("this way is blocked too")
                    continue
                (t1, b1, l1), (t2, b2, l2) = there_and_back(d1, a1, r1), there_and_back(d2, a2, r2)
                there, back, via = rounded(t1 + t2), rounded(b1 + b2), [corner]
                bends += [f"{a} to bend: {first}, {l1}", f"bend to {b}: {second}, {l2}",
                          f"{a}-{b} there {show(t1)} + {show(t2)} = {show(there)}, back {show(b1)} + {show(b2)} = {show(back)}"]
                break
        time[a, b], time[b, a], corners[a, b], corners[b, a] = there, back, via, via
        return flights, zones, bends

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for field, lines in zip(("flights", "zones", "bends"), connect(a, b, places[a], places[b]), strict=True):
                sheet[field] += lines
    sheet["seconds"] = [f"from {a}: " + ", ".join(f"to {b} {'blocked' if time[a, b] is None else show(time[a, b])}" for b in names if b != a) for a in names]
    sheet["orders"] = ", ".join(map(" ".join, orders)) + f": {len(orders)} order" + "s" * (len(orders) > 1)

    def tour(visits):
        """Lines of one tour, the sum of the flight seconds, the Wh before and after the recharge, all seconds."""
        load, here, climb, lines, sums, flown, total = sum(kg.values()), "depot", 0, [], [0.0], 0.0, 0.0
        carried, ts = show(load), []
        for stop in [*visits, "depot"]:
            extra = drop if stop in kg else alt
            seconds = rounded(time[here, stop] + climb + extra)
            energy = rounded(per_second[load] * seconds, 3)
            station = "" if stop in places else "station "
            parts = " + ".join(show(x) for x in (time[here, stop], climb, extra) if x or x is not climb)
            lines.append(f"{here} to {station}{stop} with {carried} kg: {parts} = {show(seconds)} s, {show(per_second[load], 5)}*{show(seconds)} = {show(energy, 3)} Wh")
            ts.append(show(time[here, stop]))
            sums[-1] = rounded(sums[-1] + energy, 3)
            flown, total, climb, here = rounded(flown + time[here, stop]), rounded(total + seconds), 0, stop
            carried = f"{show(load)} - {show(kg[stop])} = {show(load - kg[stop])}" if stop in kg else show(load)
            load -= kg.get(stop, 0)
            if station:
                sums.append(0.0)
                total, climb = rounded(total + inputs["charge_time_s"]), alt
        return lines, flown, sums, total, " + ".join(ts)

    def open_way(visits):
        return all(time[a, b] is not None for a, b in pairwise(["depot", *visits, "depot"]))

    allowed = []
    for order in orders:
        name = " ".join(order)
        if not open_way(order):
            sheet["tours"].append(f"{name}: a flight is blocked, NOT ALLOWED")
            continue
        lines, flown, (energy,), total, ts = tour(order)
        room, text = minus(usable, energy, 3)
        sheet["tours"].append(f"{name}: " + "; ".join(lines) + f". Sum {show(energy, 3)} Wh, room {text}: {'ALLOWED' if room >= 0 else 'NOT ALLOWED'}, "
                              f"t = {ts} = {show(flown)}, seconds = {show(total)}")
        if room >= 0:
            allowed.append((flown, name, order, [energy], total))
    if allowed:
        best = min(allowed, key=lambda one: one[0])
        sheet["choice"] = f"{best[1]} has the smallest t of the ALLOWED tours, {show(best[0])}"
    else:
        sheet["choice"] = "no tour is ALLOWED, so one recharge"
        best, sheet["recharge"] = _recharge(inputs, places, kg, orders, time, connect, tour, open_way, usable, full)
    if best is None:
        sheet["result"] = "INFEASIBLE, no tour is ALLOWED"
        return sheet, {"decision": "INFEASIBLE", "stops": [], "waypoints_per_leg": [], "est_total_time_s": 0, "est_energy_wh": 0}
    _, name, visits, sums, total = best
    energy = rounded(sum(sums))
    sheet["result"] = f"{name}: " + (f"{' + '.join(show(x, 3) for x in sums)} = " if len(sums) > 1 else "") + f"{show(energy)} Wh, {show(total)} s"
    ways = [as_rows(corners[a, b]) for a, b in pairwise(["depot", *visits, "depot"])]
    return sheet, {"decision": "DELIVER", "stops": [{"type": "DROP" if k in kg else "CHARGE", "id": k} for k in visits],
                   "waypoints_per_leg": ways if any(ways) else [], "est_total_time_s": total, "est_energy_wh": energy}


def _recharge(inputs, places, kg, orders, time, connect, tour, open_way, usable, full):
    """One recharge after a drop, at the station that is nearest to the depot and all drops together."""
    pack, reserve = inputs["uav"]["battery_wh"], inputs["uav"]["reserve_pct"]
    lines = [f"100 - {show(reserve)} = {show(100 - reserve)}, full {show(pack)}*{show(100 - reserve)}/100 = {show(full)} Wh"]
    near = {}
    for station in inputs["stations"]:
        if station["available"]:
            here = point(station)
            parts = [(k, rounded(abs(here[0] - p[0])), rounded(abs(here[1] - p[1]))) for k, p in places.items()]
            near[station["id"]] = rounded(sum(x + y for _, x, y in parts)), here
            lines.append(f"station {station['id']}: " + ", ".join(f"{k} {show(x)} + {show(y)} = {show(x + y)}" for k, x, y in parts)
                         + f", sum {' + '.join(show(x + y) for _, x, y in parts)} = {show(near[station['id']][0])}")
    if not near:
        return None, lines
    best = min(near, key=lambda k: near[k][0])
    lines.append(f"{best} is the nearest station")
    for part in zip(*(connect(best, k, near[best][1], p) for k, p in places.items()), strict=True):
        lines += [line for one in part for line in one]
    lines += [f"from {best}: " + ", ".join(f"to {k} {'blocked' if time[best, k] is None else show(time[best, k])}" for k in places),
              f"to {best}: " + ", ".join(f"from {k} {'blocked' if time[k, best] is None else show(time[k, best])}" for k in places)]
    found = []
    for order in orders:
        for i in range(1, len(order) + 1):
            visits = (*order[:i], best, *order[i:])
            if open_way(visits):
                ts = [time[a, b] for a, b in pairwise(["depot", *visits, "depot"])]
                found.append((rounded(sum(ts)), visits, i))
                lines.append(f"{' '.join(visits)}: t = {' + '.join(map(show, ts))} = {show(sum(ts))}")
    for t, visits, i in sorted(found, key=lambda one: one[0]):
        name = " ".join(visits)
        parts, _, sums, total, _ = tour(visits)
        first, one = minus(usable, sums[0], 3)
        second, two = minus(full, sums[1], 3)
        text = f"{name}: " + "; ".join(parts[:i + 1]) + f". Before the recharge {show(sums[0], 3)} Wh, room {one}"
        if first < 0:
            lines.append(text + ": NOT ALLOWED")
            continue
        lines.append(text + ". " + "; ".join(parts[i + 1:]) + f". After it {show(sums[1], 3)} Wh, room {two}: {'ALLOWED' if second >= 0 else 'NOT ALLOWED'}, "
                     f"seconds = {show(total)}")
        if second >= 0:
            return (t, name, visits, sums, total), lines
    return None, lines


NAMES = {(1, 0): "north", (0, 1): "east", (-1, 0): "south", (0, -1): "west"}
AXES = {name: axis for axis, name in NAMES.items()}
SHAPES = {"line": "straight flight", "l_shape": "two legs", "square": "square", "rectangle": "rectangle", "triangle": "equilateral triangle",
          "zigzag": "zigzag", "point": "one single target", "pentagon": "regular pentagon"}
# Corners of a regular shape with the side 1: metres forward (the first direction) and sideways.
CORNERS = {"triangle": [(1, 0), (.5, .866)], "pentagon": [(1, 0), (1.309, .951), (.5, 1.539), (-.309, .951)]}


def _name(n, e):
    return NAMES[(n > 1e-6) - (n < -1e-6), (e > 1e-6) - (e < -1e-6)]


def _to(direction, metres):
    """So many metres to one side of home give one coordinate."""
    n, e = AXES[direction]
    return f"{show(metres)} m {direction}: {'N' if n else 'E'} = 0 {'-' if n + e < 0 else '+'} {show(metres)} = {show((n + e) * metres)}"


def _walk(ways):
    """Leg by leg: the coordinate along the leg changes, the other one stays."""
    here, lines, points = (0.0, 0.0), [], []
    for i, (direction, metres) in enumerate(ways, 1):
        n, e = AXES[direction]
        new = rounded(here[0] + n * metres), rounded(here[1] + e * metres)
        old, changed = (here[0], new[0]) if n else (here[1], new[1])
        step = f"{show(old)} {'-' if n + e < 0 else '+'} {show(metres)} = {show(changed)}"
        lines.append(f"waypoint {i}: {show(metres)} m {direction}: " + (f"N = {step}, E = {show(here[1])}" if n else f"N = {show(here[0])}, E = {step}"))
        points.append(new)
        here = new
    return lines, points


def plan(row):
    """The goal is free text, so what it says is taken from the reference of the row."""
    family, wanted = row["family"], row["reference"]
    points = [(p["north_m"], p["east_m"]) for p in wanted["waypoints"]]
    alt, speed = wanted["takeoff_alt_m"], wanted["cruise_speed_mps"]
    said = f"altitude {show(alt)} m, speed {'not given, so 3' if speed is None else f'{show(speed)} m/s'}, {SHAPES[family]}"
    directions = []
    if family == "point":
        (n, e), = points
        north, east = _name(n, 0), _name(0, e)
        said += f", {show(abs(n))} m {north} and {show(abs(e))} m {east}"
        route, found = [f"waypoint 1: {_to(north, abs(n))}, {_to(east, abs(e))}"], [(rounded(n), rounded(e))]
    elif family == "zigzag":
        (n1, e1), (n2, e2), *_ = points
        first, side = (_name(n2, 0), _name(0, e1)) if abs(n2) > 1e-6 else (_name(0, e2), _name(n1, 0))
        step, off = rounded(abs(n2 + e2) / 2), rounded(abs(e1 if abs(n2) > 1e-6 else n1))
        said += f", {len(points)} legs, each advances {show(step)} m {first}, odd legs end {show(off)} m {side} of the line, even legs end on the line"
        directions, route, found = [f"forward = {first}, sideways = {side}"], [], []
        for i in range(1, len(points) + 1):
            far, wide = rounded(i * step), off if i % 2 else 0
            route.append(f"waypoint {i}, {'odd' if i % 2 else 'even'}, from home: forward {i}*{show(step)} = {_to(first, far)}, sideways {_to(side, wide)}")
            found.append(_place(first, far, side, wide))
    else:
        first, a = _name(*points[0]), rounded(math.hypot(*points[0]))
        if family == "line":
            said += f", {show(a)} m {first}"
            route, found = _walk([(first, a)])
        else:
            turn = "right" if points[0][0] * points[1][1] > points[0][1] * points[1][0] else "left"
            after = {d: _name(*((-e, n) if turn == "right" else (e, -n))) for d, (n, e) in AXES.items()}
            second = after[first]
            b = rounded(math.dist(*points[:2]))
            if family == "l_shape":
                said += f", first {show(a)} m {first}, then {show(b)} m {second}"
                directions = [f"leg 1 {first}", f"leg 2 {second}"]
                route, found = _walk([(first, a), (second, b)])
            elif family in ("square", "rectangle"):
                third = after[second]
                said += f", side {show(a)} m, first {first}, turns {turn}" if family == "square" else f", first side {show(a)} m {first}, second side {show(b)} m, turns {turn}"
                directions = [f"leg 1 {first}", f"leg 2: {turn} of {first} is {second}", f"leg 3: {turn} of {second} is {third}", "leg 4: automatic return home, no waypoint"]
                route, found = _walk([(first, a), (second, b), (third, a)])
            else:
                said += f", side {show(a)} m, first {first}, turns {turn}"
                directions, route, found = [f"forward = {first}, sideways: {turn} of {first} is {second}"], [], []
                for i, (f, s) in enumerate(CORNERS[family], 1):
                    far, wide = rounded(f * a), rounded(s * a)
                    word, way = ("backward", after[second]) if f < 0 else ("forward", first)
                    route.append(f"waypoint {i}, from home: {word} {show(abs(f), 3)}*{show(a)} = {_to(way, abs(far))}, sideways {show(s, 3)}*{show(a)} = {_to(second, wide)}")
                    found.append(_place(first, far, second, wide))
    limits = [f"altitude {minus(30, alt)[1]}", f"altitude {minus(alt, 2)[1]}"]
    if speed is not None:
        limits += [f"speed {minus(10, speed)[1]}", f"speed {minus(speed, 1)[1]}"]
    limits += [f"north {minus(200, max(abs(n) for n, _ in found))[1]}", f"east {minus(200, max(abs(e) for _, e in found))[1]}", "OK"]
    return {"request": said, "directions": directions, "route": route, "limits": limits}, {
        "goal_fits_envelope": True,
        "inputs": {"takeoff_alt_m": alt, "waypoints": as_rows(found), "cruise_speed_mps": 3 if speed is None else speed, "home_tolerance_m": 2}}


def _place(first, far, side, wide):
    (n, e), (sn, se) = AXES[first], AXES[side]
    return rounded(far * n + wide * sn), rounded(far * e + wide * se)


SHEETS = {"plan": plan, "preflight": preflight, "geofence": geofence, "diagnose": diagnose, "charge": charge, "delivery_route": delivery_route}
# The field with the sentence for the user.
WORDS = {"plan": "rationale", "preflight": "explanation", "geofence": "rationale", "diagnose": "evidence", "charge": "explanation", "delivery_route": "explanation"}


def fill(name, row, words="Sheet."):
    """The sheet of a row and the complete answer that follows from it."""
    sheet, answer = SHEETS[name](row if name == "plan" else row["input"])
    advice = {"recommendation": words} if name == "diagnose" else {}
    return sheet, {WORDS[name]: words, **answer, **advice}


def score(name, row, answer):
    if name == "plan":
        return grade_plan(row, {"admission": "ADMITTED", "inputs": answer["inputs"]})
    return get(name).grade(row, answer)


def check(name, draws, per_family=32):
    """Right answers, all answers, and the first wrong ones. Rows to refuse are left out, because refusing is about the words of the goal."""
    right, total, wrong = 0, 0, Counter()
    for draw in range(draws):
        for row in get(name).generate("train", SEED + draw, per_family):
            if row["expect"] == "REJECT" and name != "geofence":
                continue
            result = score(name, row, fill(name, row)[1])
            right, total = right + result["pass_strict"], total + 1
            if not result["pass_strict"]:
                wrong[row["family"], *result["errors"]] += 1
    return right, total, dict(wrong)


def main():
    draws = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    for name in SHEETS:
        right, total, wrong = check(name, draws)
        print(f"{name:15} {right:5} of {total}", wrong or "")


if __name__ == "__main__":
    main()
