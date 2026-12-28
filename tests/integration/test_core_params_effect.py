"""No dead parameters: every entry of the registry changes what the vehicle does."""

import re
from functools import cache

import pytest

from aeroforge.application.core_admission import VEHICLES
from aeroforge.core import vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.pilot import fly_step
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import default_params, meta, validate
from aeroforge.core.sim6 import Sim, Wind
from aeroforge.core_runner.flight import Health
from aeroforge.domain.core_release import ROOT

OK = dict(GPS=True, HOME=True, IMU=True, MAG=True, LINK=True, BAT=True, SATS=8, PCT=30)
ALT = 2.0


def gate(params, zones=()):
    g = Gate([(30.0, 0.0, -ALT), (30.0, 30.0, -ALT)], ALT, params)
    g.zones = list(zones)
    return g


@cache
def flight(changes, seconds):
    """Takeoff and two short legs in wind on sim6. Returns true position and motor speeds."""
    params = {**default_params(), **dict(changes)}
    spec = vehicle.load(VEHICLES / "quad_x_2kg.json")
    sim = Sim(spec, seed=3, wind=Wind((3.0, -2.0, 0.0), 2, 0.35))
    control, g = Controller(spec, params), Gate([(3.0, 0.0, -ALT), (3.0, 3.0, -ALT)], ALT, params)
    health = Health(sim.pack.capacity, sim.pack.capacity)
    track, cmd = [], [0.0] * sim.n
    while sim.truth.t < seconds:
        s = sim.step(cmd)
        sim.log.clear()
        readings = [Reading(r.t, r.kind, r.values, r.sats, r.fix) for r in sim.sensors()]
        health.update(readings, s.current * sim.dt)
        track.append((s.position, tuple(s.omega)))
        if s.t < 0.25:
            continue
        if g.flight.mode == "DISARMED":
            assert g.arm(health.arm_inputs(True)) == ["MODE_ARMED"]
            control.state.cruise_mps = 3.0
        p, v = control.state.p, control.state.v
        target, _ = fly_step(g, s.t, (p[0], p[1], p[2]), (v[0], v[1], v[2]), sim.dt, True, health.pct, health.fix, health.gps)
        cmd = control.step(readings, target, sim.dt)
    return track


def descent(params):
    """Vertical control far above the target: only the speed limit decides."""
    control = Controller(vehicle.load(VEHICLES / "quad_x_2kg.json"), params)
    control.state.initialized, control.state.cruise_mps = True, 3.0
    control.state.p[2] = -20.0
    level = [Reading(0.0, "gyro", (0.0, 0.0, 0.0)), Reading(0.0, "accel", (0.0, 0.0, -9.80665))]
    return control.step(level, (0.0, 0.0, 0.0), 0.0025)


def idle(params):
    """A command below the idle speed of the motors."""
    sim = Sim(vehicle.load(VEHICLES / "quad_x_2kg.json"), seed=3)
    sim.spin_min = params["MOT_SPIN_MIN"]
    return [tuple(sim.step([0.01] * sim.n).omega) for _ in range(40)]


def watch(params, zones=(), **inputs):
    """The vehicle hovers at (30, 12) on its second leg and gets the same inputs for 20 s."""
    g = gate(params, zones)
    g.flight.mode, g.flight.index = "MISSION", 1
    link, pct, fix, gps, here = (inputs.get(k, d) for k, d in [("link", True), ("pct", 90.0), ("fix", True), ("gps", (30.0, 12.0)), ("here", (30.0, 12.0, -ALT))])
    speed = inputs.get("speed", (0.0, 0.0, 0.0))
    return [(*fly_step(g, k / 4, here, speed, 0.25, link, pct, fix, gps), g.flight.mode) for k in range(80)]


FLIGHT = "RATE ATT VEL POS EST".split() + ["NAV_CLIMB_MPS", "NAV_ACCEL_MPS2", "NAV_ACCEPT_RADIUS_M", "NAV_DRAG_FILTER_S"]
CHANGED = dict(NAV_ACCEL_MPS2=1.0, NAV_BRAKE_MPS2=4.0, NAV_CLIMB_MPS=0.6, NAV_DESCENT_MPS=0.5, NAV_ACCEPT_RADIUS_M=1.5, NAV_ZONE_MARGIN_M=5.0, FS_HOLD_S=2.0, FS_NAV_ERROR_M=30.0,
               FS_LINK_ACTION="LAND", FS_BAT_ACTION="RTL", FS_GPS_ACTION="LAND", FS_NAV_ACTION="HOLD", FS_FENCE_ACTION="LAND", GF_ENABLE=False,
               GF_RADIUS_M=40.0, GF_CEILING_M=9.0, BAT_LOW_PCT=15.0, EST_GPS_VEL_WEIGHT=0.4, ARM_MIN_SATS=9, ARM_MIN_PCT=31.0)


def outcome(name, **changes):
    params = {**default_params(), **changes}
    if name == "NAV_DESCENT_MPS":
        return descent(params)
    if name == "MOT_SPIN_MIN":
        return idle(params)
    if name.startswith(tuple(FLIGHT)):
        return flight(tuple(changes.items()), 7.0 if name == "NAV_ACCEPT_RADIUS_M" else 4.5)
    if name.startswith("ARM_REQUIRE_"):
        return gate(params).arm({**OK, name.removeprefix("ARM_REQUIRE_"): False})
    if name.startswith("ARM_"):
        return gate(params).arm(OK)
    if name == "NAV_BRAKE_MPS2":
        return watch(params, link=False, speed=(0.0, 9.0, 0.0))
    if name == "NAV_ZONE_MARGIN_M":
        return watch(params, [(15.0, -4.0, 6.0)], link=False)
    if name.startswith("FS_LINK"):
        return watch(params, link=False)
    if name.startswith(("FS_BAT", "BAT")):
        return watch(params, pct=20.0)
    if name.startswith("FS_NAV"):
        return watch(params, gps=(50.0, 12.0))
    if name == "GF_CEILING_M":
        return watch(params, here=(30.0, 12.0, -10.0))
    if name == "GF_RADIUS_M":
        return watch(params, here=(30.0, 30.0, -ALT), gps=(30.0, 30.0))
    if name.startswith(("FS_FENCE", "GF")):
        return watch(params, here=(290.0, 90.0, -ALT), gps=(290.0, 90.0))
    return watch(params, fix=False)


@pytest.mark.parametrize("name", default_params())
def test_every_parameter_has_an_effect(name):
    row = meta(name)
    old, new = row["default"], CHANGED.get(name)
    if new is None:
        new = (not old) if row["type"] == "bool" else old * 1.5 + (0.1 if old == 0 else 0)
    assert new != old and validate(name, new) == []
    assert outcome(name) != outcome(name, **{name: new}), "this parameter does nothing"
    source = (ROOT / "src/aeroforge" / row["used_by"]).read_text()
    pattern = re.sub(r"^(FS|ARM_REQUIRE)_(LINK|BAT|GPS|NAV|FENCE|HOME|IMU|MAG)(_ACTION|_DELAY_S|)$", r"\1_{\3", name)
    assert name in source or pattern in re.sub(r"\{\w+\}", "{", source)
