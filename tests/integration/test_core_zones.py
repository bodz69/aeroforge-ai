"""Zones known on board: returns that keep out of them, and new waypoints during a hold. Vehicle software on sim6."""

import math
import zlib
from itertools import pairwise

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
from aeroforge.skills.geometry import distance

ALT, CRUISE = 10.0, 8.0
CORNERS = [(90.0, 0.0), (90.0, 70.0)]
BOTH = pytest.mark.parametrize("vehicle_id", ["quad_x_2kg", "hexa_x_8kg"])


def point(n, e):
    return dict(north_m=n, east_m=e)


def zone(n, e, r):
    return dict(point(n, e), radius_m=r)


def fly(vehicle_id, orders, silent_from=math.inf, zones=()):
    """Fly CORNERS. orders are (simulated second, command, fields). Returns acks and true [t, mode, (n, e), height]."""
    spec = vehicle.load(VEHICLES / f"{vehicle_id}.json")
    sim = Sim(spec, seed=9, wind=Wind((-3.0, 4.0, 0.0), 2, 0.35))
    control = Controller(spec)
    inputs = dict(takeoff_alt_m=ALT, cruise_speed_mps=CRUISE, home_tolerance_m=1, waypoints=[point(*c) for c in CORNERS])
    gate = Gate([(*c, -ALT) for c in CORNERS], ALT, default_params())
    link = Link(Commands(gate, inputs))
    health = Health(sim.pack.capacity, sim.pack.capacity)
    seq, acks, track, cmd = 0, [], [], [0.0] * sim.n
    orders = [(0, "UPLOAD_MISSION", dict(inputs=inputs)), (0, "SET_ZONES", dict(zones=list(zones))), (0.2, "ARM", {}), (0.2, "START", {}), *orders]

    def send(kind, body, now):
        nonlocal seq
        payload = dict(version=1, seq=seq, sim_s=now, type=kind, body=body)
        seq += 1
        ack = link.receive(encode(dict(payload, crc32=zlib.crc32(encode(payload)))), now, health.arm_inputs(link.alive(now)), tuple(control.state.p))
        if ack:
            acks.append(ack["result"])

    while sim.tick < 180 / sim.dt:
        s = sim.step(cmd)
        sim.log.clear()
        if sim.tick % 200 == 1 and s.t < silent_from:
            send("HEARTBEAT", {}, s.t)
        readings = [Reading(r.t, r.kind, r.values, r.sats, r.fix) for r in sim.sensors()]
        health.update(readings, s.current * sim.dt)
        while orders and s.t >= orders[0][0]:
            _, command, fields = orders.pop(0)
            send("COMMAND", dict(command=command, **fields), s.t)
        if s.t < 0.25:
            continue
        control.state.cruise_mps = CRUISE
        target, _ = fly_step(gate, s.t, tuple(control.state.p), tuple(control.state.v), sim.dt, link.alive(s.t), health.pct, health.fix, health.gps)
        track.append((s.t, gate.flight.mode, s.position[:2], -s.position[2]))
        if gate.flight.mode == "DISARMED":
            assert track[-1][3] == 0
            return acks, track
        cmd = control.step(readings, target, sim.dt)
    raise AssertionError("Did not land")


def clearance(track, z):
    return min(math.dist(r[2], (z["north_m"], z["east_m"])) for r in track) - z["radius_m"]


def deviation(track, path):
    return max(min(distance(a, b, point(*r[2])) for a, b in pairwise(path)) for r in track if r[1] == "RTL")


@BOTH
def test_link_loss_returns_around_a_zone(vehicle_id):
    # Lost on the second leg, about 30 m after the corner. The zone lies on the straight line home.
    z = zone(45, 15, 12)
    _, track = fly(vehicle_id, [], silent_from=22, zones=[z])
    start = next(r for r in track if r[1] == "RTL")
    assert 24 < start[0] < 26.5 and 85 < start[2][0] < 95 and 15 < start[2][1] < 60
    assert distance(start[2], (0, 0), z) < 12, "the straight line would cross the zone"
    assert clearance(track, z) > 1
    # Braking from cruise speed overshoots along the leg, never away from it.
    assert deviation(track, [CORNERS[1], CORNERS[0], (0, 0)]) < 1.5
    assert math.hypot(*track[-1][2]) < 1


@BOTH
def test_operator_return_without_a_way_lands_on_the_spot(vehicle_id):
    around = [zone(45, 0, 12), zone(45, 35, 12)]
    acks, track = fly(vehicle_id, [(20, "SET_ZONES", dict(zones=around)), (20, "RTL", {})])
    assert acks[-2:] == ["accepted"] * 2
    here = next(r for r in track if r[0] >= 20)[2]
    assert not any(r[1] == "RTL" for r in track)
    assert math.dist(track[-1][2], here) < 12 and min(clearance(track[-1:], z) for z in around) > 1


@BOTH
def test_new_waypoints_during_a_hold(vehicle_id):
    # The zone appears on the second leg while the vehicle is still on the first one.
    z = zone(90, 40, 12)
    detour = [(90, 0), (70, 30), (72, 62), (90, 70)]
    acks, track = fly(vehicle_id, [(12, "SET_ZONES", dict(zones=[z])), (12, "HOLD", {}), (40, "REROUTE", dict(waypoints=[point(*p) for p in detour]))])
    assert acks[-3:] == ["accepted"] * 3
    hold = [r for r in track if r[1] == "HOLD" and r[0] < 41]
    assert hold[0][0] == pytest.approx(12, abs=0.01) and hold[-1][0] == pytest.approx(40, abs=0.01)
    assert max(math.dist(r[2], hold[-1][2]) for r in hold if r[0] > 22) < 1.5
    for p in detour:
        assert min(math.dist(r[2], p) for r in track if r[0] > 40) < 2
    assert clearance(track, z) > 1 and math.hypot(*track[-1][2]) < 1
