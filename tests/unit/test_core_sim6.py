"""Analytic K1 checks, without feedback control."""

import hashlib
import json
import math
import statistics
import time
from collections import Counter

import pytest

from aeroforge.core import vehicle
from aeroforge.core.params import CONTRACTS, Row
from aeroforge.core.sim6 import (
    Sim,
    Wind,
    baro_drift,
    battery_sag,
    gps_glitch,
    gps_loss,
    mag_bias,
    motor_fail,
    wind_gust_step,
)
from aeroforge.core.vehicle import GRAVITY as G

AIR = (0.0, 0.0, -10.0)
OFF = [0.0] * 4


def spec(name: str = "quad_x_2kg") -> Row:
    return vehicle.load(CONTRACTS / "vehicles" / f"{name}.json")


def quiet(v: Row) -> None:
    v["sensors"]["noise"] = dict.fromkeys(v["sensors"]["noise"], 0.0)


def hover(v: Row) -> tuple[list[float], list[float]]:
    n = vehicle.MOTORS[v["frame"]]
    speed = math.sqrt(v["mass_kg"] * G / (n * v["prop"]["k_thrust"]))
    return [speed] * n, [speed * 60 / (math.tau * v["motor"]["max_rpm"])] * n


def test_hover() -> None:
    v = spec()
    quiet(v)
    del v["aero"]
    del v["motor"]["efficiency"]
    speeds, cmd = hover(v)
    sim = Sim(v, position=AIR, omega=speeds)
    for _ in range(4000):
        s = sim.step(cmd)
    assert abs(s.position[2] + 10) < 0.05
    assert max(map(abs, s.euler[:2])) < math.radians(0.1)


def test_free_fall() -> None:
    v = spec()
    quiet(v)
    del v["aero"]
    sim = Sim(v, position=(0.0, 0.0, -30.0))
    for _ in range(800):
        s = sim.step(OFF)
        assert s.position[2] + 30 == pytest.approx(G * s.t**2 / 2, rel=0.001)
    assert all(
        r.values == pytest.approx((0, 0, 0), abs=1e-9)
        for r in sim.sensors()
        if r.kind == "accel"
    )


@pytest.mark.parametrize("name,n", [("quad_x_2kg", 4), ("hexa_x_8kg", 6)])
@pytest.mark.parametrize("axis", [0, 1, 2])
def test_torque(name: str, n: int, axis: int) -> None:
    v = spec(name)
    arm = v["arm_length_m"]
    prop = v["prop"]
    # Command a pure axis by modulating squared speeds around a common base.
    pattern = [
        (
            -math.sin((2 * j + 1) * math.pi / n),
            math.cos((2 * j + 1) * math.pi / n),
            (-1) ** j,
        )[axis]
        for j in range(n)
    ]
    speeds = [math.sqrt(160000 + 30000 * x) for x in pattern]
    torque = 30000 * n * (prop["k_torque"] if axis == 2 else arm * prop["k_thrust"] / 2)
    inertia = v["inertia_kgm2"][("xx", "yy", "zz")[axis]]
    sim = Sim(v, position=AIR, omega=speeds)
    s = sim.step([w * 60 / (math.tau * v["motor"]["max_rpm"]) for w in speeds])
    assert s.rates[axis] / sim.dt == pytest.approx(torque / inertia, rel=0.01)
    assert all(abs(x) < 1e-10 for j, x in enumerate(s.rates) if j != axis)


def test_motor_lag() -> None:
    v = spec()
    sim = Sim(v)
    for _ in range(round(v["motor"]["tau_s"] / sim.dt)):
        s = sim.step([0.6] * 4)
    assert s.omega[0] / (0.6 * v["motor"]["max_rpm"] * math.tau / 60) == pytest.approx(
        1 - math.exp(-1), rel=0.01
    )


def test_energy() -> None:
    v = spec()
    v["motor"]["efficiency"] = 0.72
    speeds, cmd = hover(v)
    sim = Sim(v, position=AIR, omega=speeds)
    s = sim.truth
    power = sum(w**3 for w in speeds) * v["prop"]["k_torque"] / 0.72
    assert s.voltage * s.current == pytest.approx(power, rel=0.005)
    assert 25.2 - s.voltage == pytest.approx(s.current * 0.025, rel=0.01)
    output = loss = 0.0
    for _ in range(4000):
        s = sim.step(cmd)
        output += s.voltage * s.current * sim.dt
        loss += (s.current**2 * 0.025 + s.v1**2 / 0.01) * sim.dt
    # The whole run lies in the top linear OCV segment.
    assert 0.9 < s.soc < 1
    end_ocv = 6 * (4.05 + 1.5 * (s.soc - 0.9))
    removed = (25.2 + end_ocv) / 2 * (1 - s.soc) * 6000 * 3.6
    assert output == pytest.approx(removed - loss - 2000 * s.v1**2 / 2, rel=0.01)
    assert s.v1 == pytest.approx(0.01 * s.current * (1 - math.exp(-s.t / 20)), rel=0.01)


def test_sag() -> None:
    nominal = Sim(spec())
    weak = Sim(spec(), faults=[battery_sag(0.1, 0.13)])
    for _ in range(400):
        a = nominal.step([1.0] * 4)
        b = weak.step([1.0] * 4)
    assert b.depleted and not a.depleted
    assert b.thrust < a.thrust * 0.98
    assert b.omega[0] == pytest.approx(b.voltage * 650 * math.tau / 60, rel=0.005)


def test_wind() -> None:
    v = spec()
    v["aero"] = {"cd_lin": 0.8, "cd_quad": 0.1}  # high drag: fast drift convergence for the test
    speeds, cmd = hover(v)
    sim = Sim(v, position=AIR, omega=speeds, wind=(3.0, -2.0, 0.0))
    for _ in range(6000):
        s = sim.step(cmd)
    assert s.velocity == pytest.approx((3, -2, 0), abs=0.01)


def test_contact() -> None:
    sim = Sim(spec(), position=(0.0, 0.0, -1.0), velocity=(1.0, 2.0, 0.0))
    for _ in range(400):
        s = sim.step(OFF)
        assert s.position[2] <= 0
    assert s.position[2] == 0 and s.landed and s.velocity == (0, 0, 0)
    assert sim.log[-1]["n"] == sim.log[-2]["n"]


def test_sensor_rates_and_loss() -> None:
    v = spec()
    v["sensors"]["imu_hz"] = 250
    sim = Sim(v, faults=[gps_loss(0.2, 0.5)])
    for _ in range(400):
        sim.step(OFF)
    data = sim.sensors()
    assert not sim.sensors()
    assert Counter(r.kind for r in data) == dict(
        accel=250, gyro=250, gps=10, mag=50, baro=50
    )
    assert [r.t for r in data if r.kind == "gyro"] == [i / 250 for i in range(1, 251)]
    assert [r.t for r in data if r.kind == "gps" and not r.fix and r.sats == 0] == [
        0.2,
        0.3,
        0.4,
    ]


def test_noise() -> None:
    v = spec()
    v["sensors"].update(gps_hz=400, baro_hz=400, mag_hz=400)
    sim = Sim(v, seed=23)
    samples: dict[str, list[float]] = {}
    for _ in range(10000):
        sim.step(OFF)
        for r in sim.sensors():
            samples.setdefault(r.kind, []).append(r.values[0])
    for key, sd in v["sensors"]["noise"].items():
        values = samples[key.split("_")[0]]
        assert len(values) == 10000
        assert statistics.stdev(values) == pytest.approx(sd, rel=0.1)


def test_motor_fault() -> None:
    v = spec()
    speeds, cmd = hover(v)
    sim = Sim(v, position=AIR, omega=speeds, faults=[motor_fail(0, 0.05)])
    for _ in range(20):
        assert sim.step(cmd).rates == (0, 0, 0)
    p, q, r = sim.step(cmd).rates
    assert p > 0 and q < 0 and r < 0
    assert "motor_fail" in sim.log[-1]["active_faults"]
    assert "t=0.05" in sim.log[-2]["events"]


def test_other_faults() -> None:
    v = spec()
    quiet(v)
    sim = Sim(
        v,
        bias={"gyro": (0.1, 0, 0)},
        faults=[
            gps_glitch(0.031, (3.0, 1.0, 0.0)),
            mag_bias(0.1, (1.0, 2.0, 3.0)),
            baro_drift(0.1, 2.0),
            wind_gust_step(0.1, (2.0, 0.0, 0.0)),
        ],
    )
    for _ in range(80):
        sim.step(OFF)
    data = sim.sensors()
    assert [r.values[0] for r in data if r.kind == "gps"] == [3.0, 0.0]
    assert next(r.values for r in data if r.kind == "mag" and r.t == 0.2) == (22, 2, 46)
    assert next(r.values for r in data if r.kind == "baro" and r.t == 0.2) == (0.2,)
    assert next(r.values for r in data if r.kind == "gyro") == (0.1, 0, 0)
    assert sim.air == (2.0, 0.0, 0.0)
    assert "t=0.031" in sim.log[12]["events"]


def test_determinism() -> None:
    def run(seed: int, sigma: float) -> tuple[str, float]:
        sim = Sim(spec(), seed, Wind(sigma=sigma), position=AIR)
        for _ in range(200):
            sim.step(OFF)
        return hashlib.sha256(json.dumps(sim.log).encode()).hexdigest(), sim.sensors()[
            0
        ].values[0]

    assert run(1, 1.0) == run(1, 1.0)
    assert run(1, 1.0)[0] != run(2, 1.0)[0]
    a, b = run(1, 0.0), run(2, 0.0)
    assert a[0] == b[0] and a[1] != b[1]


def test_realtime() -> None:
    v = spec()
    speeds, cmd = hover(v)
    sim = Sim(v, position=AIR, omega=speeds)
    start = time.perf_counter()
    for _ in range(24000):
        sim.step(cmd)
    elapsed = time.perf_counter() - start
    print(f"60 s in {elapsed:.3f} s, {24000 / elapsed:.0f} steps/s")
    assert sim.truth.t == 60 and elapsed < 60


def test_tilted_octa_and_lion() -> None:
    v = spec()
    quiet(v)
    del v["aero"]
    v["frame"] = "octa_x"
    v["battery"]["chemistry"] = "lion"
    speeds, cmd = hover(v)
    angle = math.pi / 6
    sim = Sim(
        v,
        position=AIR,
        omega=speeds,
        attitude=(math.cos(angle / 2), math.sin(angle / 2), 0.0, 0.0),
        soc=0.3,
    )
    assert sim.truth.voltage + 0.025 * sim.truth.current == pytest.approx(
        6 * (3.3 + 3.65) / 2
    )
    for _ in range(40):
        s = sim.step(cmd)
    assert s.velocity == pytest.approx(
        (0.0, s.t * G * math.sin(angle), s.t * G * (1 - math.cos(angle)))
    )
    data = sim.sensors()
    assert next(r.values for r in data if r.kind == "accel") == pytest.approx(
        (0, 0, -G)
    )
    assert next(r.values for r in data if r.kind == "mag") == pytest.approx(
        (21, 43 * math.sin(angle), 43 * math.cos(angle))
    )


def test_yaw_integration() -> None:
    sim = Sim(spec(), position=AIR, rates=(0.0, 0.0, math.pi / 2))
    for _ in range(400):
        s = sim.step(OFF)
    assert s.attitude == pytest.approx((math.sqrt(0.5), 0.0, 0.0, math.sqrt(0.5)))
    assert s.euler == pytest.approx((0.0, 0.0, math.pi / 2))


def test_ideal_pack_and_command_bounds() -> None:
    v = spec()
    v["battery"]["r_internal_ohm"] = 0.0
    sim = Sim(v, omega=[300.0] * 4)
    assert sim.truth.voltage == pytest.approx(25.2)
    for cmd in ([1.0] * 3, [1.1] * 4, [float("nan")] * 4):
        with pytest.raises(ValueError):
            sim.step(cmd)
    assert sim.truth.t == 0.0
    assert (
        sim.step([0.001] * 4).omega == Sim(v, omega=[300.0] * 4).step([0.05] * 4).omega
    )


def test_avs_bounds() -> None:
    v = spec()
    for eta in (0.0, 1.1):
        with pytest.raises(ValueError):
            vehicle.validate(v | {"motor": v["motor"] | {"efficiency": eta}})
    with pytest.raises(ValueError):
        vehicle.validate(v | {"aero": {"cd_lin": -0.1, "cd_quad": 0.0}})


def test_example_vehicles_reach_their_speed_limit_within_tilt_and_thrust() -> None:
    """Steady level flight at limits.max_hspeed_mps: drag must be balanced within max tilt and max thrust."""
    import math

    for path in sorted((CONTRACTS / "vehicles").glob("*.json")):
        v = vehicle.load(path) if hasattr(vehicle, "load") else json.loads(path.read_text())
        speed = v["limits"]["max_hspeed_mps"]
        aero = v["aero"]
        drag = aero["cd_lin"] * speed + aero["cd_quad"] * speed * speed
        weight = v["mass_kg"] * G
        tilt = math.degrees(math.atan2(drag, weight))
        n = {"quad_x": 4, "hexa_x": 6, "octa_x": 8}[v["frame"]]
        omega_max = v["motor"]["max_rpm"] * math.tau / 60
        max_thrust = n * v["prop"]["k_thrust"] * omega_max**2
        assert tilt <= v["limits"]["max_tilt_deg"] * 0.8, (path.name, tilt)
        assert math.hypot(drag, weight) <= 0.8 * max_thrust, path.name
