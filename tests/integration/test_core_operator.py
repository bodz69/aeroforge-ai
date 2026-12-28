"""Operator commands in flight, through the vehicle's own link, gate and controller on sim6."""

import math
import zlib

import pytest

from aeroforge.application.core_admission import VEHICLES
from aeroforge.core import vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.link import Link
from aeroforge.core.fc.link_gate import Commands
from aeroforge.core.fc.pilot import fly_step
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import default_params
from aeroforge.core.sim6 import Sim, Wind
from aeroforge.core_runner.flight import Health
from aeroforge.domain.uav import canonical_contract_json as encode

ALT, CRUISE = 8.0, 8.0


def fly(vehicle_id, orders):
    """Fly a 150 m leg and send the orders (simulated second, command). Returns acks and true [t, mode, n, e, height]."""
    spec = vehicle.load(VEHICLES / f"{vehicle_id}.json")
    sim = Sim(spec, seed=4, wind=Wind((3.0, -4.0, 0.0), 2, 0.35))
    control = Controller(spec)
    inputs = dict(takeoff_alt_m=ALT, cruise_speed_mps=CRUISE, home_tolerance_m=1, waypoints=[dict(north_m=120, east_m=90)])
    gate = Gate([(120, 90, -ALT)], ALT, default_params())
    link = Link(Commands(gate, inputs))
    health = Health(sim.pack.capacity, sim.pack.capacity)
    seq, acks, track, cmd = 0, [], [], [0.0] * sim.n
    orders = [(0, dict(command="UPLOAD_MISSION", inputs=inputs)), (0.2, dict(command="ARM")), (0.2, dict(command="START")),
              *((t, dict(command=c)) for t, c in orders)]

    def send(kind, body, now):
        nonlocal seq
        payload = dict(version=1, seq=seq, sim_s=now, type=kind, body=body)
        seq += 1
        ack = link.receive(encode(dict(payload, crc32=zlib.crc32(encode(payload)))), now, health.arm_inputs(link.alive(now)), tuple(control.state.p))
        if ack:
            acks.append(ack["result"])

    while sim.tick < 100 / sim.dt:
        s = sim.step(cmd)
        sim.log.clear()
        if sim.tick % 200 == 1:
            send("HEARTBEAT", {}, s.t)
        readings = [Reading(r.t, r.kind, r.values, r.sats, r.fix) for r in sim.sensors()]
        health.update(readings, s.current * sim.dt)
        while orders and s.t >= orders[0][0]:
            send("COMMAND", orders.pop(0)[1], s.t)
        if s.t < 0.25:
            continue
        control.state.cruise_mps = CRUISE
        target, _ = fly_step(gate, s.t, tuple(control.state.p), tuple(control.state.v), sim.dt, link.alive(s.t), health.pct, health.fix, health.gps)
        track.append((s.t, gate.flight.mode, s.position[0], s.position[1], -s.position[2]))
        if gate.flight.mode == "DISARMED":
            return acks, track
        cmd = control.step(readings, target, sim.dt)
    raise AssertionError("Did not land")


@pytest.mark.parametrize("vehicle_id", ["quad_x_2kg", "hexa_x_8kg"])
def test_hold_then_return_from_the_middle_of_a_leg(vehicle_id):
    acks, track = fly(vehicle_id, [(12, "HOLD"), (30, "RTL")])
    assert acks == ["accepted"] * 5
    hold = [r for r in track if r[1] == "HOLD"]
    assert hold[0][0] == pytest.approx(12, abs=0.01) and hold[-1][0] == pytest.approx(30, abs=0.01)
    start = hold[0]
    assert math.hypot(*start[2:4]) > 30
    # Braking from cruise speed, then staying at the position of the command for longer than the 6 s of a protective hold.
    assert max(math.dist(r[2:4], start[2:4]) for r in hold) < 12
    assert max(math.dist(r[2:4], start[2:4]) for r in hold if r[0] > 22) < 1
    assert all(abs(r[4] - ALT) < 1 for r in hold)
    # The return is a straight line home, then a landing at home.
    a = next(r for r in track if r[1] == "RTL")[2:4]
    for r in track:
        if r[1] == "RTL":
            assert abs(a[0] * r[3] - a[1] * r[2]) / math.hypot(*a) < 2
    assert track[-1][4] == 0 and math.hypot(*track[-1][2:4]) < 1


@pytest.mark.parametrize("vehicle_id", ["quad_x_2kg", "hexa_x_8kg"])
def test_return_without_hold_and_landing_on_the_way(vehicle_id):
    acks, track = fly(vehicle_id, [(12, "RTL"), (15, "HOLD"), (15, "LAND")])
    # HOLD is not offered during a return.
    assert acks == ["accepted"] * 4 + ["LINK_MODE", "accepted"]
    land = [r for r in track if r[1] == "LAND"]
    assert land[0][0] == pytest.approx(15, abs=0.01) and math.hypot(*land[0][2:4]) > 5
    assert track[-1][4] == 0 and math.dist(track[-1][2:4], land[0][2:4]) < 1
