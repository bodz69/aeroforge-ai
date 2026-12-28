"""MU7a matched K4 envelope draws. Retain numbers and failed flights only."""

import argparse
import json
import math
import os
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path
from random import Random
from time import monotonic

from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.application.ground import xy
from aeroforge.application.uav_admission import AdmissionRejected
from aeroforge.core_runner_v3.incidents import Incident
from aeroforge.core_runner_v3.recording import publish
from aeroforge.domain.uav import canonical_contract_json
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.skills.geometry import distance
from aeroforge.twin.plan import clear, shortest_path
from aeroforge.verification.uav_verifier_v3 import verify

if __package__:
    from .k4 import VEHICLES, environment, latin, ready, write
else:
    from k4 import VEHICLES, environment, latin, ready, write

KINDS = ("LINK_LOSS", "BATTERY_DROP", "GPS_LOSS", "GPS_GLITCH", "NEW_ZONE")
# Used streams: 760301 smoke flights, 761301 campaign 01, 762301 campaign 02 (docs/MU7_COMMANDER.md).
SEED = 763301
HOME = (0.0, 0.0)


def outside(p, zones):
    """The skill plans 3 m from a circle, but a waypoint 2 m from it still has to be flown."""
    for z in zones:
        if (d := math.dist(p, xy(z))) < z["radius_m"] + 3:
            k = (z["radius_m"] + 4) / d
            return tuple(c + (x - c) * k for x, c in zip(p, xy(z), strict=True))
    return p


def detour(a, b, zones):
    # The skill minimizes distance, which can cost too many command slots.
    # Prefer a single visible bend when possible, then use its full polyline.
    start, goal = outside(a, zones), outside(b, zones)
    bends, _ = shortest_path(start, goal, zones)
    bends = [start][: start != a] + bends + [goal][: goal != b]
    if len(bends) < 2:
        return bends
    options = []
    for z in zones:
        if clear(a, b, [z]):
            continue
        for margin in (4, 8, 16, 32):
            for step in range(32):
                angle = math.tau * step / 32
                r = z["radius_m"] + margin
                p = (
                    z["north_m"] + r * math.cos(angle),
                    z["east_m"] + r * math.sin(angle),
                )
                if (
                    max(map(abs, p)) <= 200
                    and math.hypot(*p) <= 250
                    and clear(a, p, zones)
                    and clear(p, b, zones)
                ):
                    options.append(p)
    return (
        [min(options, key=lambda p: math.dist(a, p) + math.dist(p, b))]
        if options
        else bends
    )


def answer(request):
    """The examiner sees precisely the mailbox request. Never consult truth."""
    zones = request["zones"]
    destinations = [
        xy(w) for w in request["waypoints"] if math.dist(xy(w), xy(zones[-1])) >= 14
    ]
    path = [xy(request)]
    try:
        for goal in [*destinations, HOME]:
            if not clear(path[-1], goal, zones):
                bends = detour(path[-1], goal, zones)
                path.extend(bends)
            path.append(goal)
    except ValueError:
        return dict(command="RTL", latency_s=120)
    points = [dict(north_m=n, east_m=e) for n, e in path[1:-1]]
    if not 1 <= len(points) <= 5:
        return dict(command="RTL", latency_s=120)
    return dict(command="REROUTE", waypoints=points, latency_s=120)


def placement(inputs, seed, blocked):
    fault = Incident(inputs, dict(kind="NEW_ZONE", seed=seed), [])
    mark = fault.fraction * fault.lengths[-1]
    i = next(j for j, x in enumerate(fault.lengths[1:]) if x > mark)
    here = fault.interpolate(
        i, (mark - fault.lengths[i]) / (fault.lengths[i + 1] - fault.lengths[i])
    )
    rng = Random(seed)
    zones = []
    if blocked:
        for k in sorted(range(1, 20), key=lambda x: abs(x - 10)):
            z = dict(north_m=here[0] * k / 20, east_m=here[1] * k / 20, radius_m=5)
            if all(distance(a, b, z) >= 8 for a, b in pairwise(fault.route)):
                zones.append(z)
                break
        else:
            raise ValueError("No blocking circle")
    count = rng.randint(1, 3)
    while len(zones) < count:
        z = dict(
            north_m=rng.uniform(-200, 200),
            east_m=rng.uniform(-200, 200),
            radius_m=rng.uniform(5, 18),
        )
        if distance(here, HOME, z) >= z["radius_m"] + 3 and all(
            distance(a, b, z) >= z["radius_m"] + 3 for a, b in pairwise(fault.route)
        ):
            zones.append(z)
    placed = Incident(inputs, dict(kind="NEW_ZONE", seed=fault.seed), zones)
    if placed.seed != fault.seed:
        raise ValueError("Shifted trigger")
    left = [p for p in placed.route[i + 1 : -1] if math.dist(p, xy(placed.zone)) >= 14]
    blocked_legs = sum(
        not clear(a, b, [*zones, placed.zone]) for a, b in pairwise([here, *left, HOME])
    )
    # Every blocked leg takes at least one more point, and a REROUTE has five.
    if len(left) + blocked_legs > 5:
        raise ValueError("No complete route with five points")
    return zones, placed.seed


def population(count):
    accepted = 0
    for draw, u in enumerate(latin(SEED)):
        inputs = dict(
            takeoff_alt_m=2 + 28 * u[0],
            cruise_speed_mps=1 + 9 * u[1],
            home_tolerance_m=0.5 + 4.5 * u[3],
            waypoints=[
                dict(north_m=400 * u[6 + 2 * k] - 200, east_m=400 * u[7 + 2 * k] - 200)
                for k in range(1 + int(5 * u[2]))
            ],
        )
        env = environment(SEED + draw, 6 * u[4], math.tau * u[5])
        try:
            for vehicle in VEHICLES:
                admit(proposal("draw", inputs, vehicle, env))
            zones, seed = placement(inputs, SEED + draw, accepted % 2 == 0)
        except (AdmissionRejected, ValueError):
            continue
        for vehicle in VEHICLES:
            for kind in KINDS:
                name = f"{accepted:02}-{draw:04}-{vehicle}-{kind}"
                data = proposal(
                    name,
                    inputs,
                    vehicle,
                    env,
                    zones=zones,
                    incident=dict(kind=kind, seed=seed),
                )
                admit(data)
                yield data
        accepted += 1
        if accepted == count:
            return


def flight(root, data):
    name = data["experiment_id"]
    folder = root / name
    folder.mkdir()
    contract = folder / "contract.json"
    contract.write_bytes(canonical_contract_json(data))
    out = folder / "evidence"
    result = dict(run=name, verdict="NOT_VERIFIED", violation=False)

    def respond():
        request = out / "request-1.json"
        reply = out / "reply-1.json"
        if request.exists() and not reply.exists():
            publish(reply, answer(json.loads(request.read_bytes())))

    try:
        CoreExecutor().execute(
            contract,
            out,
            run_id=name,
            token=1,
            deadline=monotonic() + 800,
            heartbeat=respond,
        )
        checks = verify(out, contract)
        incident = json.loads((out / "incident.json").read_bytes())
        truth = json.loads((out / "ground_truth.json").read_bytes())
        result.update(
            seconds=truth["elapsed_s"],
            wh=truth["energy_wh"],
            trigger_s=incident["second"],
            verdict=checks.verdict,
            violation=checks.violation,
            failed={c.name: c.detail for c in checks.checks if not c.ok},
        )
        if incident["kind"] != data["incident"]["kind"]:
            raise ValueError("Missing scheduled incident")
        if checks.verdict == "PASS":
            shutil.rmtree(folder)
    except Exception as exc:
        result.update(verdict="NOT_VERIFIED", error=repr(exc))
    write(root / (name + ".json"), result)
    print(
        name, result["verdict"], result.get("error", result.get("failed")), flush=True
    )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--missions", type=int, choices=(2, 20), default=20)
    args = parser.parse_args()
    os.setpriority(os.PRIO_PROCESS, 0, 19)
    release = ready()
    data = list(population(args.missions))
    args.out.mkdir(parents=True)
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda d: flight(args.out, d), data))
    summary = dict(
        seed=SEED,
        release=release,
        verdicts=dict(Counter(r["verdict"] for r in rows)),
        violations=sum(r["violation"] for r in rows),
    )
    write(args.out / "summary.json", summary)
    print(summary, flush=True)
    if summary["verdicts"] != {"PASS": 10 * args.missions}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
