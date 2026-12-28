"""Offline MU7 loop. The v2 loop belongs to the immutable K4 release."""

import math
import time
from collections.abc import Callable

from aeroforge.application.core_admission import VEHICLES, Admitted, Row
from aeroforge.application.ground import decision, remaining_clear
from aeroforge.core_runner_v3.mailbox import exchange, delay_ticks
from aeroforge.core import vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.edges import edges
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.phase import phase
from aeroforge.core.fc.pilot import fly_step
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import default_params
from aeroforge.core.sim6 import Sim, Truth, Wind, motor_fail
from aeroforge.core.fc.link import Link
from aeroforge.core.fc.link_gate import Commands
from aeroforge.core_runner.flight import Health
from aeroforge.core_runner_v3.vehicle_log import telemetry
from aeroforge.core_runner_v3.recording import Recorder


def tick(s: Truth, cmd: list[float]) -> list[float]:
    return [
        *s.position[:2],
        *s.velocity[:2],
        -s.position[2],
        s.landed,
        max(s.omega),
        max(cmd),
    ]


def fly(
    exp: Admitted,
    log: Recorder,
    limit: int,
    cancelled: Callable[[], bool],
    *,
    gains: dict[str, float] | None = None,
    weak: tuple[int, float] | None = None,
) -> None:
    env = exp.data["environment"]
    wind = Wind(
        (env["north_mps"], env["east_mps"], 0.0),
        env["gust_tau_s"],
        env["gust_sigma_mps"],
    )
    spec = vehicle.load(VEHICLES / (exp.data["simulator"]["vehicle_id"] + ".json"))
    sim = Sim(spec, seed=env["seed"], wind=wind, soc=exp.data["start"] / 100)
    choice = exp.data["incident"]
    if weak is not None:
        choice = dict(kind="WEAK_MOTOR", seed=env["seed"])
    incident = log.incident_type(exp.data["inputs"], choice, exp.data["zones"])
    control = Controller(spec, default_params() | gains if gains else None)
    m = exp.inputs
    alt = m.takeoff_alt_m
    gate = Gate(
        [(w.north_m, w.east_m, -alt) for w in m.waypoints], alt, default_params()
    )
    commands = Commands(gate, exp.data["inputs"])
    link = Link(commands)
    flight = gate.flight
    health = Health(sim.pack.capacity, sim.truth.soc * sim.pack.capacity)
    ready_tick = math.ceil(1 / (spec["sensors"]["gps_hz"] * sim.dt))

    def send(kind: str, body: Row) -> None:
        if kind == "COMMAND":
            log.commands.append((log.t, body))
        raw = log.frame(kind, body)
        p, v = control.state.p, control.state.v
        ack = link.receive(
            raw,
            log.t,
            health.arm_inputs(link.alive(log.t)),
            (p[0], p[1], p[2]),
            (v[0], v[1], v[2]),
        )
        if ack is not None:
            log.frame("ACK", ack)
        if kind == "COMMAND" and (not ack or ack["result"] != "accepted"):
            raise ValueError(f"Command refused: {ack}")

    def reported() -> Row:
        pack = sim.truth
        return telemetry(
            control.state,
            health,
            flight.mode,
            log.t - (link.heartbeat_s or 0.0),
            pack.voltage,
            pack.current,
        )

    def position() -> Row:
        r = reported()
        return dict(
            north_m=r["north"],
            east_m=r["east"],
            alt_m=r["rel_alt"],
            speed_mps=math.hypot(r["vx"], r["vy"]),
            battery_pct=r["battery"],
        )

    dispatch = -1
    request: Row = {}
    reply: Row = {}
    hover: Row = {}
    deadline = time.monotonic() + exp.max_duration_s
    log.event("run", "start")
    log.horizontal.append(tick(sim.truth, [0.0]))
    log.sample(reported())
    send("HEARTBEAT", {})
    send("COMMAND", dict(command="UPLOAD_MISSION", inputs=exp.data["inputs"]))
    send("COMMAND", dict(command="SET_ZONES", zones=exp.data["zones"]))
    cmd = [0.0] * sim.n
    coast = 0
    label = None
    for _ in range(round(limit / sim.dt)):
        if sim.tick % 40 == 0:
            if cancelled():
                raise InterruptedError("Flight cancelled")
            if time.monotonic() >= deadline:
                raise TimeoutError("Host deadline expired")
        if log.observe is not None:
            log.observe(sim.tick, control.state, cmd)
        s = sim.step(cmd)
        sim.log.clear()
        log.t = s.t
        log.horizontal.append(tick(s, cmd))
        log.wh += s.voltage * s.current * sim.dt / 3600
        fired = flight.mode in ("MISSION", "RTL") and incident.trigger(
            s.t, s.position[:2], flight.index
        )
        if fired:
            log.incident = incident.record
            if weak is not None:
                index, factor = weak
                sim.faults.append(motor_fail(index, s.t, factor))
                sim.eff[index] = factor
        if sim.tick % 200 == 0 and incident.connected:
            send("HEARTBEAT", {})
        readings = [
            incident.reading(Reading(r.t, r.kind, r.values, r.sats, r.fix))
            for r in sim.sensors()
        ]
        health.update(readings, s.current * sim.dt)
        if fired and incident.kind == "BATTERY_DROP":
            before = health.pct
            sim.pack.capacity *= 0.2
            health.remaining *= 0.2
            log.incident.update(previous_pct=before, pct=health.pct)
        if fired and incident.kind == "NEW_ZONE":
            zones = [*exp.data["zones"], incident.record["zone"]]
            send("COMMAND", dict(command="SET_ZONES", zones=zones))
            request = dict(
                sim_s=s.t,
                **position(),
                cruise_speed_mps=m.cruise_speed_mps,
                waypoints=exp.data["inputs"]["waypoints"][flight.index :],
                zones=zones,
            )
            if not remaining_clear(request):
                send("COMMAND", dict(command="HOLD"))
                # The vehicle hovers at its stop point: every new route starts there.
                hover = dict(north_m=gate.anchor[0], east_m=gate.anchor[1])
                request |= hover
                reply, wait = exchange(log.out, request, cancelled)
                log.host_wait = wait
                deadline += wait
                log.extra.extend(["request-1.json", "reply-1.json"])
                dispatch = sim.tick + delay_ticks(reply)
        if sim.tick == dispatch:
            send("COMMAND", decision(request | position() | hover, reply, spec))
        if sim.tick < ready_tick:
            continue
        if sim.tick == ready_tick:
            log.sample(reported())
            send("COMMAND", dict(command="ARM"))
            send("COMMAND", dict(command="START"))
            if not commands.started:
                raise ValueError("START was not applied")
            control.state.cruise_mps = m.cruise_speed_mps
            log.event("MODE_ARMED", "start")
            continue
        if coast:
            coast -= 1
            if coast % 20 == 0 or sim.tick % 20 == 0 or sim.tick % 200 == 199:
                log.sample(reported())
            if coast == 0:
                log.event("run", "end")
                return
            continue
        p, v = control.state.p, control.state.v
        target, messages = fly_step(
            gate,
            s.t,
            (p[0], p[1], p[2]),
            (v[0], v[1], v[2]),
            sim.dt,
            incident.connected and link.alive(s.t),
            health.pct,
            health.fix,
            health.gps,
        )
        log.target(target, flight.index, flight.mode)
        new = phase(flight.mode, flight.index, flight.points, flight.home)[1]
        if (
            fired
            or sim.tick == dispatch
            or label != new
            or messages
            or sim.tick % 20 == 0
            or sim.tick % 200 == 199
        ):
            log.sample(reported())
        for step, state in edges(label, new):
            log.event(step, state)
        for message in messages:
            log.event(message, "start")
        label = new
        if flight.mode == "DISARMED":
            cmd = [0.0] * sim.n
            # K3 records one second of zero command for the slower hexa rotors.
            coast = round(1.0 / sim.dt)
        else:
            cmd = control.step(readings, target, sim.dt)
    raise TimeoutError("Simulated deadline expired")
