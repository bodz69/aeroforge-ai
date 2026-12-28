"""Independent MU7 examiner. Replay clocks, commands, injections and truth geometry."""

import csv
import json
import math
import os
import zlib
from dataclasses import asdict, dataclass
from io import StringIO
from itertools import pairwise
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile

from aeroforge.application.core_admission import Admitted, Row
from aeroforge.application.core_admission_v3 import (
    POLICY,
    VERIFIER_ID,
    VERIFIER_POLICY,
    admit,
    verifier_sha256,
)
from aeroforge.domain.core_release import ROOT, digest
from aeroforge.domain.uav import canonical_contract_json as encode
from aeroforge.verification import uav_verifier as v1, uav_verifier_v2 as v2
from aeroforge.verification.uav_verifier_v2 import _require as require, _distance, Point

type Ticks = list[list[float]]
type Commands = list[tuple[float, Row]]
HOME = (0.0, 0.0)
ARTIFACTS = (*v2.ARTIFACTS, "incident.json", "vehicle_log.csv", "commands.csv")


@dataclass(frozen=True)
class Result(v1.VerificationResult):
    violation: bool


def tick(t: float) -> int:
    seconds = v1._number(t, "simulation time")
    i = round(seconds * 400)
    require(i >= 0 and abs(seconds - i / 400) < 1e-9, "Off-clock evidence")
    return i


def edge(events: list[Row], step: str, state: str = "start") -> int:
    (i,) = [
        tick(e["sim_s"]) for e in events if e["step"] == step and e["state"] == state
    ]
    return i


def frames(
    raw: bytes, samples: list[Row], events: list[Row], commands: Commands, loss: int
) -> None:
    counts = [0, 0]
    pending: int | None = None
    i = j = k = last = 0
    beat = -200
    for line in raw.splitlines():
        f = v1._object(line)
        require(encode(f) == line, "Noncanonical frame")
        crc = f.pop("crc32")
        require(type(crc) is int and zlib.crc32(encode(f)) == crc, "Frame CRC")
        require(
            set(f) == {"seq", "version", "sim_s", "type", "body"}
            and type(f["version"]) is int
            and f["version"] == 1,
            "Frame version",
        )
        kind, body, seq = f["type"], f["body"], f["seq"]
        side = int(kind not in ("HEARTBEAT", "COMMAND"))
        now = tick(f["sim_s"])
        require(
            last <= now
            and type(seq) is int
            and seq == counts[side]
            and isinstance(body, dict),
            "Frame order",
        )
        require(pending is None or (kind == "ACK" and last == now), "Missing ACK")
        require(now <= 40 or k >= 4, "Flight before START")
        counts[side] += 1
        last = now
        if kind == "HEARTBEAT":
            require(
                body == {} and now == beat + 200 and now < loss, "Heartbeat injection"
            )
            beat = now
        elif kind == "COMMAND":
            t, expected = commands[k]
            require(
                now == tick(t)
                and beat >= 0
                and now - beat <= 400
                and encode(body) == encode(expected),
                "Unexpected ground command",
            )
            k += 1
            pending = seq
        elif kind == "ACK":
            require(
                pending is not None
                and encode(body) == encode(dict(seq=pending, result="accepted")),
                "ACK mismatch",
            )
            pending = None
        elif kind == "TELEMETRY":
            require(
                encode(body) == encode(samples[i])
                and body["sim_s"] == f["sim_s"]
                and (not body["armed"] or k >= 4),
                "Telemetry mismatch",
            )
            require(
                abs(body["link_age_s"] - (now - max(0, beat)) / 400) < 1e-9, "Link age"
            )
            i += 1
        elif kind == "EVENT":
            require(
                encode(body) == encode(events[j]) and body["sim_s"] == f["sim_s"],
                "Event mismatch",
            )
            j += 1
        else:
            raise ValueError("Frame type")
    require(
        (i, j, k, pending) == (len(samples), len(events), len(commands), None)
        and beat + 200 >= min(last + 1, loss),
        "Incomplete transcript",
    )


def review(raw: dict[str, bytes], samples: list[Row], commands: Commands) -> None:
    def rows(name: str) -> list[list[str]]:
        return list(csv.reader(StringIO(raw[name].decode()), strict=True))

    require(
        rows("commands.csv")
        == [
            ["t_s", "command", "body"],
            *[[str(t), b["command"], encode(b).decode()] for t, b in commands],
        ],
        "Command log",
    )
    width = max(1, math.ceil(samples[-1]["sim_s"] / 240))
    groups: dict[int, list[Row]] = {}
    for s in samples:
        groups.setdefault(max(1, math.ceil(s["sim_s"] / width)), []).append(s)
    table = rows("vehicle_log.csv")
    require(
        table[0]
        == "t_s north_m east_m alt_m speed_mps battery_pct mode sats gps_error_m link_age_s".split()
        and len(groups) <= 240,
        "Log format",
    )
    for row, g in zip(table[1:], groups.values(), strict=True):
        last = g[-1]
        err = max(
            (
                math.dist((r["north"], r["east"]), r["gps"])
                for r in g
                if r["fix"] and tick(r["sim_s"]) % 40 == 0
            ),
            default=0.0,
        )
        expected = [
            last["sim_s"],
            last["north"],
            last["east"],
            last["rel_alt"],
            math.hypot(last["vx"], last["vy"]),
            last["battery"],
            last["core_mode"],
            min(r["sats"] for r in g),
            err,
            max(r["link_age_s"] for r in g),
        ]
        require(row == list(map(str, expected)), "Changed vehicle log")


def path_home(
    here: Point, points: list[Point], index: int, zones: list[Row]
) -> list[Point]:
    paths = [[here, *via, HOME] for via in ([], points[:index][::-1], points[index:])]
    clear = [
        p
        for p in paths
        if all(
            _distance(z["north_m"], z["east_m"], a, b) >= z["radius_m"] + 1
            for a, b in pairwise(p)
            for z in zones
        )
    ]
    return min(clear, key=lambda p: sum(math.dist(a, b) for a, b in pairwise(p)))


def planned_zone(data: Row, route: list[Point]) -> tuple[int, Row]:
    """Reconstruct the draw independently, including all rejected seeds."""
    lengths = [0.0]
    for a, b in pairwise(route):
        lengths.append(lengths[-1] + math.dist(a, b))
    seed = data["incident"]["seed"]
    minimum = 46 + 3 * data["inputs"]["cruise_speed_mps"]
    for k in range(seed, seed + 256000, 1000):
        mark = Random(k).uniform(0.25, 0.60) * lengths[-1]
        i = sum(x <= mark for x in lengths) - 1
        if i >= len(route) - 2 or lengths[i + 1] < mark + 1:
            continue
        u = (mark - lengths[i]) / (lengths[i + 1] - lengths[i])
        a, b = route[i : i + 2]
        origin = (a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]))
        for j in range(i, len(route) - 1):
            a, b = route[j : j + 2]
            for f in (
                [1.0]
                if k % 2
                else [
                    x / 16 for x in (8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15)
                ]
            ):
                if lengths[j] + (lengths[j + 1] - lengths[j]) * f < mark + minimum:
                    continue
                centre = (
                    b
                    if f == 1
                    else (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
                )
                if math.hypot(*centre) < 25 or math.dist(centre, origin) < minimum:
                    continue
                z = dict(north_m=centre[0], east_m=centre[1], radius_m=12)
                for via in ([], route[1 : i + 1][::-1], route[i + 1 : -1]):
                    if clear([origin, *via, HOME], data["zones"] + [z]):
                        return k, z
    raise ValueError("Impossible airspace change")


def clear(path: list[Point], zones: list[Row]) -> bool:
    return all(
        _distance(z["north_m"], z["east_m"], a, b) >= z["radius_m"] + 2
        for z in zones
        for a, b in pairwise(path)
    )


def reported(r: Row) -> Row:
    return dict(
        north_m=r["north"],
        east_m=r["east"],
        alt_m=r["rel_alt"],
        speed_mps=math.hypot(r["vx"], r["vy"]),
        battery_pct=r["battery"],
    )


def authorized(
    exp: Admitted, r: Row, reply: Row, zones: list[Row], place: Point
) -> Row:
    fallback = dict(command="RTL")
    if reply.get("latency_s", 180) >= 180:
        return fallback
    cmd = reply.get("command")
    if cmd == "LAND" and set(reply) == {"command", "latency_s"}:
        return dict(command="LAND")
    if cmd != "REROUTE" or set(reply) != {"command", "waypoints", "latency_s"}:
        return fallback
    points = reply["waypoints"]
    if not isinstance(points, list) or not 1 <= len(points) <= 5:
        return fallback
    path = [place]
    for w in points:
        if (
            not isinstance(w, dict)
            or set(w) != {"north_m", "east_m"}
            or any(type(x) not in (int, float) or abs(x) > 200 for x in w.values())
            or math.hypot(*w.values()) > 250
        ):
            return fallback
        path.append((w["north_m"], w["east_m"]))
    path.append(HOME)
    seconds = 1.1 * (
        sum(math.dist(a, b) for a, b in pairwise(path)) / exp.inputs.cruise_speed_mps
        + max(0, r["rel_alt"])
        + 3 * (len(path) - 1)
        + 6
    )
    budget = exp.estimate.capacity_wh * (r["battery"] - 25) / 100
    if (
        not clear(path, zones)
        or seconds * exp.estimate.wh / exp.estimate.seconds > budget
    ):
        return fallback
    return dict(command=cmd, waypoints=points)


def airspace(
    exp: Admitted,
    raw: dict[str, bytes],
    incident: Row,
    inj: int,
    ticks: Ticks,
    targets: list[Row],
    route: list[Point],
    samples: dict[int, Row],
    commands: Commands,
    report: v1._Assessment,
) -> None:
    idx = next(r["index"] for r in reversed(targets) if tick(r["sim_s"]) < inj)
    navigation(targets, ticks, route, exp.inputs.takeoff_alt_m, inj)
    z = incident["zone"]
    centre = (z["north_m"], z["east_m"])
    zones = exp.data["zones"] + [z]
    require(
        len(zones) <= 8
        and math.dist(ticks[inj][:2], centre) >= 45 + 3 * exp.inputs.cruise_speed_mps,
        "Zone lead",
    )
    path_home((ticks[inj][0], ticks[inj][1]), route[1:-1], idx, zones)
    r = samples[inj]
    t = r["sim_s"]
    commands.append((t, dict(command="SET_ZONES", zones=zones)))
    if not clear([(r["north"], r["east"]), *route[idx + 1 :]], zones):
        commands.append((t, dict(command="HOLD")))
        request = v1._object(raw["request-1.json"])
        place = (request["north_m"], request["east_m"])
        require(
            math.dist(place, stop(r["north"], r["east"], r["vx"], r["vy"])[1]) < 1e-6,
            "Hover place",
        )
        expected = dict(
            reported(r),
            sim_s=t,
            north_m=place[0],
            east_m=place[1],
            cruise_speed_mps=exp.inputs.cruise_speed_mps,
            waypoints=exp.data["inputs"]["waypoints"][idx:],
            zones=zones,
        )
        require(encode(request) == encode(expected), "Ground request mismatch")
        reply = v1._object(raw["reply-1.json"])
        delay = v1._number(reply["latency_s"], "latency")
        due = inj + (math.ceil(delay * 400) if 0 <= delay <= 180 else 72000)
        require(
            all(
                row["core_mode"] == "HOLD"
                for i, row in samples.items()
                if inj <= i < due
            ),
            "Interrupted hover",
        )
        end = samples[due]
        require(
            math.dist((end["north"], end["east"]), place) <= 1, "Hover away from its place"
        )
        commands.append((end["sim_s"], authorized(exp, end, reply, zones, place)))
    else:
        require(
            "request-1.json" not in raw and "reply-1.json" not in raw,
            "Spurious mailbox",
        )
    for j, p in enumerate(route[idx + 1 : -1], idx + 1):
        if math.dist(p, centre) >= 14:
            nearest = min(math.dist(s[:2], p) for s in ticks[inj:] if s[4] > 0)
            report.check(f"remaining_{j}", nearest <= 2, str(nearest))
    report.check(
        "return_home",
        math.hypot(*ticks[-1][:2]) <= report.thresholds["home_tolerance_m"],
        "Home tolerance",
    )


def trigger(
    data: Row, incident: Row, ticks: Ticks, targets: list[Row], route: list[Point]
) -> int:
    choice = data["incident"]
    if not choice:
        require(not incident, "Unexpected incident")
        return 0
    seed = choice["seed"]
    if choice["kind"] == "NEW_ZONE":
        seed, zone = planned_zone(data, route)
        require(encode(incident["zone"]) == encode(zone), "Moved zone")
    fraction = Random(seed).uniform(0.25, 0.60)
    lengths = [math.dist(a, b) for a, b in pairwise(route)]
    threshold = sum(lengths) * fraction
    if threshold:
        for target, end in pairwise(targets):
            if target["mode"] not in ("MISSION", "RTL"):
                continue
            j = target["index"]
            a, b = route[j : j + 2]
            start = sum(lengths[:j])
            if start + lengths[j] < threshold:
                continue
            for i in range(tick(target["sim_s"]) + 1, tick(end["sim_s"]) + 1):
                n, e = ticks[i][:2]
                projection = (
                    ((n - a[0]) * (b[0] - a[0]) + (e - a[1]) * (b[1] - a[1]))
                    / lengths[j]
                    if lengths[j]
                    else 0.0
                )
                if start + min(lengths[j], max(0.0, projection)) >= threshold:
                    require(
                        incident["seed"] == seed
                        and incident["kind"] == choice["kind"]
                        and incident["fraction"] == fraction
                        and tick(incident["second"]) == i,
                        "Wrong incident or trigger",
                    )
                    return i
    require(not incident, "Unreached trigger")
    return 0


def navigation(
    targets: list[Row], ticks: Ticks, route: list[Point], alt: float, until: int
) -> None:
    """Only a truth-confirmed arrival may advance the uploaded mission."""
    index = 0
    for r in targets:
        i = tick(r["sim_s"])
        if i >= until:
            break
        mode = r["mode"]
        if mode == "TAKEOFF":
            require(index == 0 and r["point"] == [0, 0, -alt], "Takeoff target")
            continue
        if r["index"] != index:
            require(
                r["index"] == index + 1
                and math.dist([*ticks[i][:2], ticks[i][4]], [*route[index + 1], alt])
                <= 2,
                "Early waypoint advance",
            )
            index += 1
        if index == len(route) - 2:
            require(
                mode in ("HOLD", "RTL")
                and r["point"] == [*route[-2 if mode == "HOLD" else -1], -alt],
                "Unexpected return",
            )
        else:
            require(
                mode == "MISSION" and r["point"] == [*route[index + 1], -alt],
                "Unplanned target",
            )


def stop(n: float, e: float, vn: float, ve: float) -> tuple[bool, Point]:
    """Where a steady 6 m/s² brings the vehicle to rest. Below 3.5 m/s its own place."""
    speed = math.hypot(vn, ve)
    if speed <= 3.5:
        return False, (n, e)
    return True, (n + vn * speed / 12, e + ve * speed / 12)


def braking_limit(radius: float, speed: float) -> float:
    """K3 allows its radius at 3 m/s. A faster vehicle also gets the longer way at 6 m/s²."""
    return radius + max(0.0, speed**2 - 9) / 12


def reaction(
    exp: Admitted,
    incident: Row,
    inj: int,
    events: list[Row],
    samples: dict[int, Row],
    ticks: Ticks,
    targets: list[Row],
    route: list[Point],
    land: int,
    report: v1._Assessment,
) -> None:
    p = v1._object((ROOT / "policies/failsafe_verifier.v1.json").read_bytes())
    kind = incident["kind"]
    fault, action, delay = {
        "GPS_LOSS": ("GPS", "HOLD", 2),
        "LINK_LOSS": ("LINK", "RTL", 3),
        "BATTERY_DROP": ("BAT", "LAND", 1),
        "GPS_GLITCH": ("NAV", "LAND", 0),
    }[kind]
    names = [
        e["step"] for e in events if e["step"].startswith(("FS_", "ACTION_", "CLEAR_"))
    ]
    expected = ["FS_" + fault, "ACTION_" + action]
    if fault in ("GPS", "NAV"):
        expected.append("CLEAR_" + fault)
    require(names == expected, "Protective action sequence")
    fs = edge(events, names[0])
    start = edge(events, names[1])
    require(
        inj / 400 + delay - p["clock_slack_s"]
        <= fs / 400
        <= start / 400
        <= inj / 400 + delay + p["deadline_slack_s"],
        "K3 response timing",
    )
    navigation(targets, ticks, route, exp.inputs.takeoff_alt_m, start)
    require(samples[start]["core_mode"] == action, "Action mode")
    if fault == "BAT":
        before = incident["previous_pct"]
        require(
            math.isclose(before * p["capacity_fraction"], incident["pct"])
            and samples[inj]["battery"] == incident["pct"] <= 25 < before,
            "Battery injection",
        )
    if fault in ("GPS", "NAV"):
        first = ((inj + 39) // 40) * 40
        clear = edge(events, names[2])
        if fault == "GPS":
            require(
                tick(incident["end_s"]) == inj + 2000
                and all(
                    not samples[i]["fix"] and samples[i]["sats"] == 0
                    for i in range(first, first + 2000, 40)
                )
                and samples[first + 2000]["fix"],
                "GPS outage",
            )
            expected_s = inj / 400 + p["gps_outage_s"]
        else:
            rng = Random(incident["seed"])
            rng.random()
            angle = rng.random() * math.tau
            delta = [30 * math.cos(angle), 30 * math.sin(angle)]
            r = samples[first]
            require(
                tick(incident["fix_s"]) == first
                and incident["offset_m"] == delta
                and r["fix"]
                and r["gps"]
                == [a + b for a, b in zip(incident["original"], delta, strict=True)]
                and min(
                    math.dist(r["gps"], xy)
                    for xy in (ticks[first][:2], [r["north"], r["east"]])
                )
                > p["innovation_m"],
                "GPS innovation",
            )
            expected_s = inj / 400 + 0.1
        require(abs(clear / 400 - expected_s) <= p["deadline_slack_s"], "Clear timing")
    after = [
        r for r in targets if start <= tick(r["sim_s"]) and r["mode"] != "DISARMED"
    ]
    active = next(r for r in reversed(targets) if tick(r["sim_s"]) <= start)
    if active not in after:
        after.insert(0, active)
    paths = list(pairwise(route))
    here = samples[start]
    moving, place = stop(here["north"], here["east"], here["vx"], here["vy"])
    if action == "RTL":
        home = path_home(place, route[1:-1], active["index"], exp.data["zones"])
        paths.extend(pairwise(home))
        points = [r["point"] for r in after if r["mode"] == "RTL"]
        planned = home if moving else home[1:]
        # A vehicle that is already at the first corner goes straight on to the next one.
        corner = [*planned[0], exp.inputs.takeoff_alt_m]
        if (
            not moving
            and len(points) + 1 == len(planned)
            and math.dist([*ticks[start][:2], ticks[start][4]], corner) <= 2
        ):
            del planned[0]
        require(
            len(points) == len(planned)
            and all(
                math.dist(a, [*b, -exp.inputs.takeoff_alt_m]) < 1e-6
                for a, b in zip(points, planned)
            ),
            "Incorrect RTL targets",
        )
        require(
            math.dist(
                [*ticks[land][:2], ticks[land][4]], [0, 0, exp.inputs.takeoff_alt_m]
            )
            <= p["arrival_radius_m"]
            and all(math.hypot(*s[:2]) <= p["arrival_radius_m"] for s in ticks[land:]),
            "RTL landing",
        )
        report.check(
            "return_home",
            math.hypot(*ticks[-1][:2]) <= report.thresholds["home_tolerance_m"],
            "Home tolerance",
        )
    else:
        anchor = active["point"]
        pos = ticks[start][:2]
        require(
            math.dist(anchor[:2], place) < 1e-6
            and math.dist((here["north"], here["east"]), pos) <= p["anchor_error_m"]
            and all(r["point"][:2] == anchor[:2] for r in after),
            "Local anchor",
        )
        if action == "HOLD":
            require(
                abs((land - start) / 400 - p["hold_s"]) <= p["clock_slack_s"]
                and all(
                    max(abs(s[4] - ticks[start][4]), abs(s[4] + anchor[2]))
                    <= p["hold_altitude_error_m"]
                    for s in ticks[start:land]
                ),
                "Protective hold",
            )
        else:
            require(start == land, "Delayed LAND")
        require(
            all(
                r["mode"] == "LAND" and r["point"][2] >= 0
                for r in after
                if tick(r["sim_s"]) >= land
            ),
            "Abandoned landing",
        )
        drift = max(math.dist(pos, s[:2]) for s in ticks[start:])
        allowed = braking_limit(
            p["braking_radius_m"], math.hypot(*ticks[start][2:4])
        )
        report.check("local_braking", drift <= allowed, f"{drift} of {allowed}")
        require(
            ticks[land][4] - ticks[land + round(400 * p["descent_after_s"])][4]
            >= p["min_descent_m"]
            and math.dist(anchor[:2], ticks[-1][:2]) <= p["arrival_radius_m"],
            "Local descent or touchdown",
        )
    deviation = max(
        min(_distance(s[0], s[1], a, b) for a, b in paths) for s in ticks[inj:]
    )
    report.check("max_route_distance_m", deviation <= 2, str(deviation))


def evaluate(directory: Path, exp: Admitted, report: v1._Assessment) -> None:
    data = exp.data
    manifest = v1._object((directory / "manifest.json").read_bytes())
    require(
        manifest["status"] == "FINALIZED" and manifest["lifecycle"] == "COMPLETED",
        "Incomplete flight",
    )
    raw = {name: (directory / name).read_bytes() for name in ARTIFACTS}
    for name in ("request-1.json", "reply-1.json"):
        if (directory / name).exists():
            raw[name] = (directory / name).read_bytes()
    if not v1._artifact_integrity(manifest, raw, report):
        return
    identity = dict(run_id=data["experiment_id"], experiment_contract_sha256=exp.sha256)
    bindings = dict(
        **identity, simulator=data["simulator"], environment=data["environment"]
    )
    truth = v1._object(raw["ground_truth.json"])
    require(
        all(
            encode(manifest[k]) == encode(truth[k]) == encode(val)
            for k, val in bindings.items()
        )
        and manifest["policy_sha256"] == data["policy_ref"]["sha256"]
        and manifest["verifier_sha256"] == report.verifier_sha256
        and manifest["runner_sha256"]
        == v1._object(POLICY.read_bytes())["runner_sha256"]
        and type(manifest["fencing_token"]) is int
        and manifest["fencing_token"] > 0
        and v1._number(manifest["host_wait_s"], "host wait") >= 0,
        "Manifest or truth binding",
    )
    telemetry, events = [
        [v1._object(line) for line in raw[name].splitlines()] for name in ARTIFACTS[:2]
    ]
    require(
        all(r[k] == v for r in telemetry + events for k, v in identity.items()),
        "Crossed evidence",
    )
    policy = v1._object(VERIFIER_POLICY.read_bytes())
    require(policy["id"] == VERIFIER_ID, "Verifier policy")
    report.thresholds = v1._thresholds(dict(policy, id=v1.VERIFIER_ID))
    report.thresholds["home_tolerance_m"] = min(
        exp.inputs.home_tolerance_m, policy["home_tolerance_cap_m"]
    )
    ticks: Ticks = truth["ticks"]
    end = len(ticks) - 1
    targets: list[Row] = truth["targets"]
    samples = {tick(r["sim_s"]): r for r in telemetry}
    times = list(samples)
    require(
        len(times) == len(telemetry) >= policy["min_samples"]
        and times[0] == 0
        and times[-1] == end == tick(truth["elapsed_s"])
        and 0 < end <= exp.max_duration_s * 400
        and all(0 < b - a <= 400 * policy["max_gap_s"] for a, b in pairwise(times))
        and (len(times) - 1) * 400 >= policy["min_rate_hz"] * end,
        "Sample rate, gaps or duration",
    )
    require(
        edge(events, "run") == 0
        and edge(events, "run", "end") == end
        and events[0]["step"] == events[-1]["step"] == "run"
        and all(
            tick(a["sim_s"]) <= tick(b["sim_s"]) and a["wall_time"] <= b["wall_time"]
            for a, b in pairwise(events)
        )
        and all(
            v1._event(dict(r, monotonic_s=r["sim_s"])).state != "error" for r in events
        ),
        "Event clock",
    )
    age = (
        v1._number(manifest["finalized_wall_time"], "finalization")
        - events[-1]["wall_time"]
    )
    report.check(
        "freshness",
        events[-1]["wall_time"] > 0 and 0 <= age <= policy["max_freshness_s"],
        str(age),
    )
    start, land, off = (
        edge(events, "takeoff", "end"),
        edge(events, "MODE_LAND"),
        edge(events, "MODE_DISARMED"),
    )
    report.check(
        "landing_and_coast",
        0 < start < land < off == end - 400
        and bool(ticks[0][5])
        and bool(ticks[off][5])
        and bool(ticks[-1][5])
        and ticks[-1][6] <= 0.1
        and not telemetry[-1]["armed"]
        and samples[off]["core_mode"] == "DISARMED",
        f"Final rotor speed {ticks[-1][6]} rad/s after {(end - off) / 400} s",
    )
    require(
        all(tick(a["sim_s"]) < tick(b["sim_s"]) for a, b in pairwise(targets))
        and targets[0]["mode"] == "TAKEOFF"
        and targets[-1]["mode"] == "DISARMED"
        and tick(targets[-1]["sim_s"]) == off,
        "Target order",
    )
    route = [HOME, *[(w.north_m, w.east_m) for w in exp.inputs.waypoints], HOME]
    incident = v1._object(raw["incident.json"])
    inj = trigger(data, incident, ticks, targets, route)
    changed = incident.get("kind") == "NEW_ZONE"
    if not changed:
        require(manifest["host_wait_s"] == 0, "Unexpected host wait")
        require(len(raw) == len(ARTIFACTS), "Unexpected mailbox")
    zones = data["zones"]
    peak = radius = speed = 0.0
    breach = False
    for i, s in enumerate(ticks):
        n, e, vn, ve, h, ground, omega, cmd = s
        require(
            all(
                type(v) in (int, float) and math.isfinite(v)
                for v in (n, e, vn, ve, h, omega, cmd)
            )
            and type(ground) is bool
            and 0 <= cmd <= 1
            and omega >= 0
            and h >= 0
            and (i <= off or (ground and h == cmd == 0)),
            "Truth tick",
        )
        peak = max(peak, h)
        radius = max(radius, math.hypot(n, e))
        if start <= i <= land:
            speed = max(speed, math.hypot(vn, ve))
        breach |= any(
            math.hypot(n - z["north_m"], e - z["east_m"]) < z["radius_m"] for z in zones
        )
    if changed:
        z = incident["zone"]
        breach |= any(
            math.hypot(s[0] - z["north_m"], s[1] - z["east_m"]) < z["radius_m"]
            for s in ticks[inj:]
        )
    ceiling = min(
        policy["max_alt_m"], exp.inputs.takeoff_alt_m + policy["altitude_allowance_m"]
    )
    report.check("ceiling", peak <= ceiling, str(peak))
    report.check("zones", not breach, "400 Hz clearance")
    report.check("geofence", radius <= policy["geofence_m"], str(radius))
    report.check(
        "max_ground_speed_mps",
        speed <= exp.inputs.cruise_speed_mps + policy["speed_allowance_mps"],
        str(speed),
    )
    commands: Commands = [
        (0.0, dict(command="UPLOAD_MISSION", inputs=data["inputs"])),
        (0.0, dict(command="SET_ZONES", zones=zones)),
        (0.1, dict(command="ARM")),
        (0.1, dict(command="START")),
    ]
    if changed:
        airspace(
            exp, raw, incident, inj, ticks, targets, route, samples, commands, report
        )
    frames(
        raw["aerolink.jsonl"],
        telemetry,
        events,
        commands,
        inj if incident.get("kind") == "LINK_LOSS" else end + 1,
    )
    review(raw, telemetry, commands)
    require(
        math.isclose(samples[0]["battery"], data["start"])
        and all(
            r["t"] == r["sim_s"] and r["armed"] == (40 < i < off)
            for i, r in samples.items()
        ),
        "Initial charge or armed interval",
    )
    require(
        abs(ticks[start][4] - exp.inputs.takeoff_alt_m)
        <= policy["takeoff_alt_tolerance_m"],
        "Takeoff altitude",
    )
    if changed:
        require(
            not any(e["step"].startswith(("ACTION_", "FS_")) for e in events),
            "Unexpected protection",
        )
    elif inj:
        reaction(
            exp, incident, inj, events, samples, ticks, targets, route, land, report
        )
    else:
        # Frozen K4 checks take positions from truth, never from the navigation filter.
        adapted = []
        for i, r in samples.items():
            n, e, vn, ve, h, g = ticks[i][:6]
            adapted.append(
                dict(
                    r,
                    north=n,
                    east=e,
                    vx=vn,
                    vy=ve,
                    rel_alt=h,
                    lat=math.degrees(n / 6371000),
                    lon=math.degrees(e / 6371000),
                    in_air=h > 0,
                    landed_state="ON_GROUND" if g else "IN_AIR",
                )
            )
        v2.flight_checks(adapted, events, exp.inputs, report)
        v2._tracking([s[:4] for s in ticks], adapted, events, exp.inputs, report)
        report.thresholds["max_alt_m"] = ceiling


def verify(evidence_dir: Path, contract_path: Path) -> Result:
    report = v1._Assessment()
    incomplete = False
    try:
        report.verifier_sha256 = verifier_sha256()
        data = v1._object(contract_path.read_bytes())
        report.contract_sha256 = digest(encode(data))
        evaluate(evidence_dir, admit(data, run_id=data["experiment_id"]), report)
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        OverflowError,
        RecursionError,
        StopIteration,
        AttributeError,
        csv.Error,
    ) as exc:
        incomplete = isinstance(exc, OSError)
        report.check("evidence", False, str(exc) or type(exc).__name__)
    base = report.result(incomplete=incomplete)
    violation = any(not c.ok and c.name in ("zones", "ceiling") for c in base.checks)
    result = Result(
        base.verdict,
        VERIFIER_ID,
        base.verifier_sha256,
        base.contract_sha256,
        base.effective_thresholds,
        base.checks,
        violation,
    )
    path = evidence_dir.resolve().parent / "verification.json"
    if path == contract_path.resolve():
        raise ValueError("Output would overwrite contract")
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(asdict(result), stream, allow_nan=False, indent=2)
    os.replace(stream.name, path)
    return result
