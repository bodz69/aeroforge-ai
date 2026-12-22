"""K3 sim6 fault rig and recorder. Only the examiner reads truth positions."""

import argparse
import hashlib
import json
import math
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from random import Random

from aeroforge.application.uav_admission import UavPolicy
from aeroforge.core import k2, vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.pilot import fly_step
from aeroforge.core.params import Row, default_params, meta
from aeroforge.core.sim6 import Fault, Sim, Wind, gps_glitch, gps_loss
from aeroforge.verification import failsafe_verifier as examiner

POLICY = k2.ROOT / "policies/failsafe_verifier.v1.json"
P = json.loads(POLICY.read_bytes())
KINDS = ("LINK", "BAT", "GPS", "NAV")
CHECKS = ("GPS", "HOME", "IMU", "MAG", "LINK", "BAT", "MIN_SATS", "MIN_PCT", "PASS")
type Case = tuple[str, int, str, str]


def population() -> list[Case]:
    flights = [
        (name, seed, k, opt["value"])
        for name, seed, k in product(k2.VEHICLES, range(10), KINDS)
        for opt in meta(f"FS_{k}_ACTION")["values"]
        if opt["value"] != "NONE"
    ]
    return flights + [
        (name, 0, "ARM", check) for name, check in product(k2.VEHICLES, CHECKS)
    ]


def wind(seed: int) -> Wind:
    rng = Random(seed)
    theta, speed = math.tau * rng.random(), rng.uniform(3, 6)
    return Wind(
        (speed * math.cos(theta), speed * math.sin(theta), 0.0), tau=2, sigma=0.35
    )


def write(path: Path, data: object) -> None:
    with path.open("x") as stream:
        json.dump(data, stream, allow_nan=False, separators=(",", ":"))
        stream.write("\n")


def record(out: Path, case: Case) -> None:
    name, seed, kind, action = case
    params = default_params()
    params["GF_RADIUS_M"] = P["radius_m"]
    health: Row = dict(
        GPS=True, HOME=True, IMU=True, MAG=True, LINK=True, BAT=True, SATS=12, PCT=100
    )
    if kind != "ARM":
        params[f"FS_{kind}_ACTION"] = action
    elif action.startswith("MIN_"):
        health[action[4:]] = params["ARM_" + action] - 1
    elif action != "PASS":
        health[action] = False

    inj = P["inject_s"]
    failures: list[Fault] = []
    if kind == "GPS":
        failures.append(gps_loss(inj, inj + P["gps_outage_s"]))
    if kind == "NAV":
        failures.append(gps_glitch(inj, (P["gps_glitch_north_m"], 0.0, 0.0)))
    spec = vehicle.load(k2.ROOT / f"contracts/core/vehicles/{name}.json")
    sim = Sim(spec, seed=seed, wind=wind(seed), faults=failures)
    control = Controller(spec)
    alt = k2.MISSION.takeoff_alt_m
    pilot = Gate(
        [(w.north_m, w.east_m, -alt) for w in k2.MISSION.waypoints], alt, params
    )
    readings: list[Row] = []
    events: list[Row] = []
    faults: list[Row] = []
    target = (0.0, 0.0, 0.0)
    cmd = [0.0] * sim.n
    peak_alt = peak_radius = peak_motor = 0.0

    def sample() -> None:
        s = sim.truth
        n, e, d = s.position
        readings.append(
            dict(
                t=s.t,
                n=n,
                e=e,
                h=-d,
                ground=s.landed,
                armed=pilot.flight.mode != "DISARMED",
                cmd=max(cmd),
                omega=max(s.omega),
                target=target,
            )
        )

    def log(ids: list[str]) -> None:
        events.extend(dict(t=sim.truth.t, id=i) for i in ids)

    sample()
    log(pilot.arm(health))
    denied = pilot.flight.mode == "DISARMED"
    stop = 1.0 if denied else P["timeout_s"]
    off = False
    link = fix = True
    gps = (0.0, 0.0)
    rated = sim.pack.capacity
    remaining = rated
    while sim.truth.t < stop:
        s = sim.step(cmd)
        sim.log.clear()
        t = s.t
        data = k2.adapt(sim.sensors())
        for r in data:
            if r.kind == "gps":
                fix = r.fix is True
                gps = (r.values[0], r.values[1])
        # BMS measures current and counts remaining coulombs against rated capacity.
        remaining = max(0.0, remaining - s.current * sim.dt)
        p, v = control.state.p, control.state.v
        pos = (p[0], p[1], p[2])
        if t == inj and kind != "ARM":
            fault: Row = dict(kind=kind, t=t)
            if kind == "LINK":
                link = False
                fault.update(connected=link)
            elif kind == "BAT":
                fault.update(previous_pct=100 * remaining / rated)
                sim.pack.capacity *= P["capacity_fraction"]
                remaining *= P["capacity_fraction"]
                fault.update(
                    capacity=sim.pack.capacity / rated, pct=100 * remaining / rated
                )
            elif kind == "GPS":
                fault.update(fix=fix, end=inj + P["gps_outage_s"])
            else:
                fault.update(fix=fix, gps=gps, estimate=pos[:2])
            faults.append(fault)
        previous = target
        messages: list[str] = []
        if not off:
            target, messages = fly_step(
                pilot,
                t,
                pos,
                (v[0], v[1], v[2]),
                sim.dt,
                link,
                100 * remaining / rated,
                fix,
                gps,
            )
            log(messages)
            if pilot.flight.mode == "DISARMED":
                cmd = [0.0] * sim.n
                if not denied:
                    off = True
                    stop = min(stop, t + 1.0)
            else:
                cmd = control.step(data, target, sim.dt)
        peak_radius = max(peak_radius, math.hypot(*s.position[:2]))
        peak_alt = max(peak_alt, -s.position[2])
        peak_motor = max(peak_motor, max(cmd), max(s.omega))
        if (
            sim.tick % 40 == 0
            or messages
            or previous != target
            or t == inj
            or t >= stop
        ):
            sample()
    write(
        out / "case.json",
        dict(
            vehicle=name,
            seed=seed,
            kind=kind,
            action=action,
            health=health,
            params=params,
            peak_alt=peak_alt,
            peak_radius=peak_radius,
            peak_motor=peak_motor,
            wind=sim.wind.velocity,
        ),
    )
    write(out / "truth.json", readings)
    write(out / "events.json", events)
    write(out / "faults.json", faults)


def run_case(task: tuple[Path, Case]) -> Row:
    output, case = task
    name, seed, kind, action = case
    directory = output / f"{name}-{seed:02d}-{kind}-{action}"
    directory.mkdir()
    result: Row = dict(vehicle=name, seed=seed, kind=kind, action=action)
    try:
        record(directory, case)
        result.update(examiner.verify(directory))
        hashes = {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(directory.glob("*.json"))
        }
        write(directory / "hashes.json", hashes)
        result["evidence_sha256"] = hashlib.sha256(
            (directory / "hashes.json").read_bytes()
        ).hexdigest()
    except Exception as exc:
        result.update(verdict="NOT_VERIFIED", reason=f"{type(exc).__name__}: {exc}")
    write(directory / "result.json", result)
    return result


def summarize(rows: list[Row]) -> Row:
    if sorted(
        (r["vehicle"], r["seed"], r["kind"], r["action"]) for r in rows
    ) != sorted(population()):
        raise ValueError("Missing, duplicate or unexpected cases")
    counts = {
        k: sum(r["verdict"] == "PASS" and r["kind"] == k for r in rows)
        for k in (*KINDS, "ARM")
    }
    return dict(
        accepted=sum(counts.values()) == len(rows),
        passes=counts,
        runner_sha256=k2.runner_hash(),
        verifier_sha256=hashlib.sha256(
            Path(examiner.__file__).read_bytes()
        ).hexdigest(),
        policy_sha256=hashlib.sha256(POLICY.read_bytes()).hexdigest(),
        image_digest=json.loads(k2.POLICY.read_bytes())["allowed_image_digest"],
        runs=rows,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=10)
    args = parser.parse_args()
    k2.site(k2.WORLD.read_bytes(), UavPolicy(**json.loads(k2.POLICY.read_bytes())))
    args.output.mkdir(parents=True)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run_case, [(args.output, c) for c in population()]))
    summary = summarize(rows)
    write(args.output / "summary.json", summary)
    print(json.dumps(summary["passes"]))
    return int(not summary["accepted"])


if __name__ == "__main__":
    raise SystemExit(main())
