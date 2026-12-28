"""Two development flights in sim6. No mission submission or external transport."""

import json
import math

from aeroforge.application.core_admission import VEHICLES, VERIFIER_POLICY
from aeroforge.application.core_params import review
from aeroforge.core import params, vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.pilot import fly_step
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import Row
from aeroforge.core.sim6 import Sim, Wind
from aeroforge.core_runner.flight import Health
from aeroforge.domain.core_release import POLICY, check_release, digest
from aeroforge.domain.uav import canonical_contract_json

SKILL = "core_trial"
SITE = {"radius_m": 300, "ceiling_m": 40}
SEED = 3
WIND = Wind((3.0, -2.0, 0.0), 2, 0.35)
SIDE, ALT = 12.0, 4.0
CORNERS = [(SIDE, 0.0), (SIDE, SIDE), (0.0, SIDE)]
LINK_LOSS_S = 15.5


def policy() -> Row:
    data: Row = json.loads(POLICY.read_bytes())
    return data


def spec_for(name: str) -> Row:
    if name not in policy()["vehicles"]:
        raise ValueError("Unknown vehicle")
    return vehicle.load(VEHICLES / f"{name}.json")


def content(vehicle_id: str, overrides: Row, link_loss: bool) -> Row:
    return dict(vehicle=vehicle_id, overrides=dict(sorted(overrides.items())), site=SITE, link_loss=link_loss,
                release_id=policy()["release_id"])


def fingerprint(inputs: Row) -> str:
    return digest(canonical_contract_json(inputs))


def compare(inputs: Row) -> Row:
    """Repeat the admission checks in the worker in case the release changed in the queue."""
    config = policy()
    check_release(config["release_id"], config["release_sha256"])
    overrides = inputs["overrides"]
    spec = spec_for(inputs["vehicle"])
    loss = inputs["link_loss"]
    if inputs != content(spec["id"], overrides, loss) or review(overrides, spec, SITE)["errors"]:
        raise ValueError("Invalid or stale settings")
    defaults = params.default_params()
    baseline = _flight(spec, defaults, loss)
    trial = _flight(spec, defaults | overrides, loss)
    return dict(digest=fingerprint(inputs), seed=SEED, wind_mps=WIND.velocity,
                default=baseline, trial=trial, passed=baseline["passed"] and trial["passed"])


def _flight(spec: Row, values: Row, link_loss: bool) -> Row:
    limits = json.loads(VERIFIER_POLICY.read_bytes())
    catalog = params.verified_json("messages.v2.json")["messages"]
    sim = Sim(spec, seed=SEED, wind=WIND)
    sim.spin_min = values["MOT_SPIN_MIN"]
    control = Controller(spec, values)
    control.state.cruise_mps = 3.0
    gate = Gate([(n, e, -ALT) for n, e in CORNERS], ALT, values)
    health = Health(sim.pack.capacity, sim.pack.capacity)
    cmd = [0.0] * sim.n
    path = [[0.0, 0.0]]
    messages: list[Row] = []
    energy = deviation = overshoot = 0.0
    airborne = at_height = disarmed = False
    reached = 0
    stop = 120.0

    def log(ids: list[str]) -> None:
        for code in ids:
            messages.append(dict(t=round(sim.truth.t, 3), id=code, vi=catalog[code]["vi"]))

    while sim.truth.t < stop:
        s = sim.step(cmd)
        sim.log.clear()
        n, e, down = s.position
        energy += s.voltage * s.current * sim.dt / 3600
        if sim.tick % 80 == 0:
            path.append([round(n, 3), round(e, 3)])
        airborne |= down < 0
        at_height |= -down >= ALT - limits["takeoff_alt_tolerance_m"]
        # Distance to the nearest finite side of the square, including outside corners.
        outside = math.hypot(max(-n, n - SIDE, 0), max(-e, e - SIDE, 0))
        deviation = max(deviation, outside or min(n, e, SIDE - n, SIDE - e))
        if reached < len(CORNERS) and math.dist((n, e), CORNERS[reached]) <= limits["waypoint_reach_m"]:
            reached += 1
        # Projection beyond each turn along its incoming heading (north, east, south).
        if gate.flight.mode in ("MISSION", "HOLD", "RTL"):
            i = gate.flight.index
            for j in (i - 1, i):
                if 0 <= j < len(CORNERS):
                    overshoot = max(overshoot, (n - SIDE, e - SIDE, -n)[j])
        if disarmed:
            continue
        readings = [Reading(r.t, r.kind, r.values, r.sats, r.fix) for r in sim.sensors()]
        health.update(readings, s.current * sim.dt)
        if s.t < 0.25:
            continue
        if gate.flight.mode == "DISARMED":
            log(gate.arm(health.arm_inputs(True)))
            if gate.flight.mode == "DISARMED":
                break
        p, v = control.state.p, control.state.v
        target, codes = fly_step(
            gate, s.t, (p[0], p[1], p[2]), (v[0], v[1], v[2]), sim.dt,
            not link_loss or s.t < LINK_LOSS_S, health.pct, health.fix, health.gps,
        )
        log(codes)
        if gate.flight.mode == "DISARMED":
            disarmed = True
            stop = min(stop, s.t + 0.5)
            cmd = [0.0] * sim.n
        else:
            cmd = control.step(readings, target, sim.dt)

    path.append([round(n, 3), round(e, 3)])
    landed = airborne and disarmed and s.landed
    error = math.hypot(n, e)
    home = landed and error <= limits["home_tolerance_cap_m"]
    if link_loss:
        completed = any(m["id"] == "FS_LINK" for m in messages)
    else:
        completed = reached == len(CORNERS)
    passed = home and at_height and completed and deviation <= limits["route_tolerance_m"]
    return dict(landed_at_home=home, passed=passed, path=path, messages=messages,
                max_deviation_m=round(deviation, 3), corner_overshoot_m=round(overshoot, 3),
                landing_error_m=round(error, 3) if landed else None, energy_wh=round(energy, 3))
