"""K2 sim6 experiment. Only the recorder has access to truth and host clocks."""

import argparse
import hashlib
import json
import math
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from random import Random

from aeroforge.application.uav_admission import UavPolicy, admit
from aeroforge.core import vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.flight import Flight
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import Row
from aeroforge.core.sim6 import Sim, Truth, Wind
from aeroforge.core.sim6 import Reading as SimReading
from aeroforge.domain.uav import (
    ContentRef,
    ExperimentContract,
    MissionInputs,
    Simulator,
    Waypoint,
)
from aeroforge.uav_runner.evidence import finalize, record
from aeroforge.verification import uav_verifier

ROOT = Path(__file__).resolve().parents[3]
POLICY = ROOT / "policies/uav.v1.json"
WORLD = Path("/opt/px4-gazebo/share/gz/worlds/default.sdf")
VEHICLES = ("quad_x_2kg", "hexa_x_8kg")
MISSION = MissionInputs(8, (Waypoint(20, 0), Waypoint(20, 20), Waypoint(0, 20)), 3, 2)
SEEDS = range(20)
TIMEOUT = 180
type Site = tuple[float, float]


def adapt(readings: list[SimReading]) -> list[Reading]:
    return [Reading(r.t, r.kind, r.values, r.sats, r.fix) for r in readings]


def wind(seed: int) -> Wind:
    angle = math.tau * Random(seed).random()
    return Wind((3 * math.cos(angle), 3 * math.sin(angle), 0.0), tau=2, sigma=0.35)


def site(world: bytes, policy: UavPolicy) -> Site:
    if hashlib.sha256(world).hexdigest() != policy.world_sha256:
        raise ValueError("Unexpected world digest")
    node = ET.fromstring(world).find("world")
    if node is None or node.get("name") != policy.world:
        raise ValueError("Unexpected world")
    coords = node.find("spherical_coordinates")
    if coords is None:
        raise ValueError("Missing world origin")
    return float(coords.findtext("latitude_deg", "")), float(
        coords.findtext("longitude_deg", "")
    )


def contract_for(run_id: str) -> ExperimentContract:
    raw = POLICY.read_bytes()
    policy = UavPolicy(**json.loads(raw))
    contract = ExperimentContract(
        run_id,
        Simulator(policy.px4_release, policy.allowed_image_digest, policy.world_sha256),
        "takeoff_navigate_rth_land.v1",
        MISSION,
        ContentRef(policy.id, hashlib.sha256(raw).hexdigest()),
        ContentRef(uav_verifier.VERIFIER_ID, uav_verifier.verifier_sha256()),
    )
    return admit(json.loads(contract.canonical_json()), run_id=run_id).contract


def telemetry(truth: Truth, mode: str, origin: Site) -> Row:
    n, e, d = truth.position
    lat, lon = origin
    return dict(
        sim_s=truth.t,
        north=n,
        east=e,
        rel_alt=-d,
        lat=lat + math.degrees(n / 6_371_000),
        lon=lon + math.degrees(e / (6_371_000 * math.cos(math.radians(lat)))),
        armed=mode != "DISARMED",
        in_air=d < 0,
        landed_state="ON_GROUND" if truth.landed else "IN_AIR" if d < 0 else "CONTACT",
        flight_mode="RETURN_TO_LAUNCH" if mode == "RTL" else mode,
        core_mode=mode,
    )


@dataclass
class Trace:
    samples: list[Row]
    events: list[Row]
    final: Truth
    complete: bool


def fly(name: str, seed: int, origin: Site, *, realtime: bool = False) -> Trace:
    """Fly from rest. Only paced runs are eligible for finalized verifier evidence."""
    if name not in VEHICLES or seed not in SEEDS:
        raise ValueError("Undeclared case")
    spec = vehicle.load(ROOT / f"contracts/core/vehicles/{name}.json")
    sim = Sim(spec, seed=seed, wind=wind(seed))
    control = Controller(spec)
    alt = MISSION.takeoff_alt_m
    flight = Flight([(wp.north_m, wp.east_m, -alt) for wp in MISSION.waypoints], alt)
    events: list[Row] = []
    samples: list[Row] = []
    start = time.monotonic()

    def event(step: str, state: str) -> None:
        events.append(
            dict(
                step=step,
                state=state,
                monotonic_s=time.monotonic(),
                wall_time=time.time(),
                sim_s=sim.truth.t,
            )
        )

    def sample() -> None:
        if realtime:
            time.sleep(max(0, start + sim.truth.t - time.monotonic()))
        stamp = time.monotonic()
        samples.append(
            dict(
                telemetry(sim.truth, flight.mode, origin),
                monotonic_s=stamp,
                t=stamp - start,
            )
        )

    event("run", "start")
    sample()
    flight.arm()
    cmd = [0.0] * sim.n
    state = control.state
    done = False
    for _ in range(round(TIMEOUT / sim.dt)):
        sim.step(cmd)
        sim.log.clear()
        readings = adapt(sim.sensors())
        p, v = state.p, state.v
        target, changes = flight.step((p[0], p[1], p[2]), (v[0], v[1], v[2]), sim.dt)
        done = flight.mode == "DISARMED"
        if changes or sim.tick % 40 == 0 or done:
            # The sample captures arrival before closing the preceding window.
            sample()
            for step, edge in changes:
                event(step, edge)
        if done:
            # Remove power and record the actual coast-down after the disarm event.
            for i in range(200):
                sim.step([0.0] * sim.n)
                sim.sensors()
                if (i + 1) % 40 == 0:
                    sample()
            break
        cmd = control.step(readings, target, sim.dt)
    event("run", "end" if done else "error")
    return Trace(samples, events, sim.truth, done)


def runner_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted((ROOT / "src/aeroforge/core").rglob("*.py")):
        raw = path.read_bytes()
        digest.update(f"{path.relative_to(ROOT)}\0{len(raw)}\0".encode())
        digest.update(raw)
    return digest.hexdigest()


def run_case(case: tuple[Path, str, int, Site]) -> Row:
    output, name, seed, origin = case
    run_id = f"k2-{name}-{seed:02d}"
    directory = output / run_id
    evidence = directory / "evidence"
    evidence.mkdir(parents=True)
    row: Row = dict(
        vehicle=name, seed=seed, run_id=run_id, mean_wind=wind(seed).velocity
    )
    try:
        contract = contract_for(run_id)
        path = directory / "contract.json"
        path.write_bytes(contract.canonical_json())
        identity = dict(run_id=run_id, experiment_contract_sha256=contract.sha256)
        trace = fly(name, seed, origin, realtime=True)
        truth = dict(
            engine="sim6",
            controller="AeroForge",
            seed=seed,
            vehicle=name,
            wind=asdict(wind(seed)),
            final=asdict(trace.final),
            completed=trace.complete,
        )
        for filename, records in (
            ("events.jsonl", trace.events),
            ("telemetry.jsonl", trace.samples),
            ("ground_truth.json", [truth]),
        ):
            with (evidence / filename).open("x") as stream:
                for item in records:
                    record(stream, item, identity=identity)
        manifest = finalize(
            evidence,
            run_id,
            contract,
            runner_hash(),
            "COMPLETED" if trace.complete else "TIMEOUT",
        )
        result = uav_verifier.verify(evidence, path)
        row.update(
            verdict=result.verdict,
            sim_s=trace.final.t,
            home_m=math.hypot(*trace.final.position[:2]),
            failed=[asdict(check) for check in result.checks if not check.ok],
            contract_sha256=contract.sha256,
            runner_sha256=manifest["runner_sha256"],
            verifier_sha256=result.verifier_sha256,
            manifest_sha256=hashlib.sha256(
                (evidence / "manifest.json").read_bytes()
            ).hexdigest(),
        )
    except Exception as exc:
        # Retain an execution failure and continue the rest of the declared matrix.
        row.update(verdict="NOT_VERIFIED", error=f"{type(exc).__name__}: {exc}")
    (directory / "result.json").write_text(
        json.dumps(row, indent=2, allow_nan=False) + "\n"
    )
    return row


def summarize(rows: list[Row]) -> Row:
    cases = [(row["vehicle"], row["seed"]) for row in rows]
    if sorted(cases) != sorted(product(VEHICLES, SEEDS)):
        raise ValueError("Expected the full declared matrix exactly once")
    passes = {
        name: sum(row["vehicle"] == name and row["verdict"] == "PASS" for row in rows)
        for name in VEHICLES
    }
    return dict(
        passes=passes, accepted=all(n == len(SEEDS) for n in passes.values()), runs=rows
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run K2 inside the policy image via scripts/k2.sh"
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=10)
    args = parser.parse_args()
    policy = UavPolicy(**json.loads(POLICY.read_bytes()))
    origin = site(WORLD.read_bytes(), policy)
    args.output.mkdir(parents=True)
    cases = [
        (args.output, name, seed, origin) for name, seed in product(VEHICLES, SEEDS)
    ]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run_case, cases))
    summary = summarize(rows)
    (args.output / "summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n"
    )
    print(json.dumps(summary["passes"]))
    return int(not summary["accepted"])


if __name__ == "__main__":
    raise SystemExit(main())
