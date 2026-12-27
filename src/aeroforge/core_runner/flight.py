"""Simulated transport and plant. Only the recorder reads the truth trajectory."""

import math
import time
from collections.abc import Callable
from importlib import import_module

from aeroforge.application.core_admission import VEHICLES, Admitted, Row
from aeroforge.core import vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.edges import edges
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.phase import phase
from aeroforge.core.fc.pilot import fly_step
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import default_params
from aeroforge.core.sim6 import Sim, Truth, Wind
from aeroforge.core_runner.recording import Recorder


def telemetry(s: Truth, mode: str, sats: int) -> Row:
    n, e, d = s.position
    return dict(
        north=n,
        east=e,
        rel_alt=-d,
        lat=math.degrees(n / 6371000),
        lon=math.degrees(e / 6371000),
        vx=s.velocity[0],
        vy=s.velocity[1],
        vz=s.velocity[2],
        voltage_v=s.voltage,
        current_a=s.current,
        battery=100 * s.soc,
        sats=sats,
        armed=mode != "DISARMED",
        in_air=d < 0,
        core_mode=mode,
        landed_state="ON_GROUND" if s.landed else "IN_AIR" if d < 0 else "CONTACT",
        flight_mode="RETURN_TO_LAUNCH" if mode == "RTL" else mode,
    )


def fly(exp: Admitted, log: Recorder, limit: int, cancelled: Callable[[], bool]) -> None:
    env = exp.data["environment"]
    wind = Wind((env["north_mps"], env["east_mps"], 0.0), env["gust_tau_s"], env["gust_sigma_mps"])
    spec = vehicle.load(VEHICLES / (exp.data["simulator"]["vehicle_id"] + ".json"))
    sim = Sim(spec, seed=env["seed"], wind=wind)
    control = Controller(spec)
    m = exp.inputs
    alt = m.takeoff_alt_m
    gate = Gate([(w.north_m, w.east_m, -alt) for w in m.waypoints], alt, default_params())
    # Load vehicle modules only after verifying the installed release. No fallback.
    commands = import_module("aeroforge.core.fc.link_gate").Commands(gate, exp.data["inputs"])
    link = import_module("aeroforge.core.fc.link").Link(commands)
    if not hasattr(control.state, "cruise_mps"):
        raise RuntimeError("Core does not support requested cruise speed")
    flight = gate.flight
    health = dict(GPS=True, HOME=True, IMU=True, MAG=True, BAT=True, SATS=12, PCT=100)
    sats = 12

    def send(kind: str, body: Row) -> None:
        raw = log.frame(kind, body)
        p = control.state.p
        ack = link.receive(raw, log.t, health, (p[0], p[1], p[2]))
        if ack is not None:
            log.frame("ACK", ack)
        if kind == "COMMAND" and (not ack or ack["result"] != "accepted"):
            raise ValueError(f"Command refused: {ack}")

    deadline = time.monotonic() + exp.max_duration_s
    log.event("run", "start")
    log.sample(telemetry(sim.truth, flight.mode, sats))
    send("HEARTBEAT", {})
    send("COMMAND", dict(command="UPLOAD_MISSION", inputs=exp.data["inputs"]))
    send("COMMAND", dict(command="ARM"))
    send("COMMAND", dict(command="START"))
    if not commands.started:
        raise ValueError("START was not applied")
    control.state.cruise_mps = m.cruise_speed_mps
    log.event("MODE_ARMED", "start")
    cmd = [0.0] * sim.n
    fix, gps = True, (0.0, 0.0)
    remaining = sim.pack.capacity
    coast = 0
    label = None
    for _ in range(round(limit / sim.dt)):
        if sim.tick % 40 == 0:
            if cancelled():
                raise InterruptedError("Flight cancelled")
            if time.monotonic() >= deadline:
                raise TimeoutError("Host deadline expired")
        s = sim.step(cmd)
        sim.log.clear()
        log.t = s.t
        log.wh += s.voltage * s.current * sim.dt / 3600
        remaining -= s.current * sim.dt
        if sim.tick % 200 == 0:
            send("HEARTBEAT", {})
        readings = [Reading(r.t, r.kind, r.values, r.sats, r.fix) for r in sim.sensors()]
        if coast:
            coast -= 1
            if coast % 20 == 0:
                log.sample(telemetry(s, flight.mode, sats))
            if coast == 0:
                log.event("run", "end")
                return
            continue
        for r in readings:
            if r.kind == "gps":
                fix, sats, gps = r.fix is True, r.sats or 0, (r.values[0], r.values[1])
        p, v = control.state.p, control.state.v
        target, messages = fly_step(
            gate,
            s.t,
            (p[0], p[1], p[2]),
            (v[0], v[1], v[2]),
            sim.dt,
            link.alive(s.t),
            100 * remaining / sim.pack.capacity,
            fix,
            gps,
        )
        new = phase(flight.mode, flight.index, flight.points, flight.home)[1]
        if label != new or messages or sim.tick % 20 == 0:
            log.sample(telemetry(s, flight.mode, sats))
        for step, state in edges(label, new):
            log.event(step, state)
        for message in messages:
            log.event(message, "start")
        label = new
        if flight.mode == "DISARMED":
            cmd = [0.0] * sim.n
            coast = round(0.5 / sim.dt)
        else:
            cmd = control.step(readings, target, sim.dt)
    raise TimeoutError("Simulated deadline expired")
