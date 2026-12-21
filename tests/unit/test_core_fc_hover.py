"""Closed-loop hover with noisy sim6 sensors and a displaced start."""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _commands(vehicle, samples):
    """Wire the AI modules together using only configuration and sensor samples."""
    from aeroforge.core.fc.attitude import attitude_error
    from aeroforge.core.fc.attitude_p import attitude_p
    from aeroforge.core.fc.complementary import complementary
    from aeroforge.core.fc.horizontal import horizontal
    from aeroforge.core.fc.hover import hover_force
    from aeroforge.core.fc.mixer import allocate
    from aeroforge.core.fc.position import position_p
    from aeroforge.core.fc.rate import rate_pid
    from aeroforge.core.fc.thrust import thrust_setpoint
    from aeroforge.core.fc.velocity import velocity_pid
    from aeroforge.core.fc.vertical import vertical
    from aeroforge.core.sim6.model import rotate
    from aeroforge.core.vehicle import GRAVITY

    dt = 1 / vehicle["sensors"]["imu_hz"]
    cap = vehicle["motor"]["max_rpm"] * math.tau / 60
    inertia = vehicle["inertia_kgm2"]
    moments = [inertia[k] for k in ("xx", "yy", "zz")]
    q = (1, 0, 0, 0)
    previous = (0, 0, 0)
    p, v, vi, ri = ([0.0] * 3 for _ in range(4))
    initialized = False
    for readings in samples:
        data = {r.kind: r.values for r in readings if r.fix is not False}
        gyro, accel = data["gyro"], data["accel"]
        q = complementary(q, gyro, accel, dt, 0.04)
        an, ae, az = rotate(q, accel)
        acceleration = (an, ae, az + GRAVITY)
        gps = data.get("gps")
        baro = data.get("baro")
        if not initialized and baro:
            p[2] = -baro[0]
            initialized = True
        for i in (0, 1):
            fix = (gps[i], gps[i + 3]) if gps else None
            p[i], v[i] = horizontal(p[i], v[i], acceleration[i], dt, fix, 0.05, 0.8)
        h, up = vertical(-p[2], -v[2], -acceleration[2], dt, baro[0] if baro else None, 0.08, 0.08)
        p[2], v[2] = -h, -up
        demand = []
        for i, target in enumerate((0, 0, -10)):
            speed = position_p(target, p[i], 0.55, 1.0, 1.0) if initialized else 0
            a, vi[i] = velocity_pid(speed, v[i], acceleration[i], vi[i], dt, 1.3, 0.03, 0.03, 0.3)
            demand.append(a)
        force = hover_force(tuple(demand), vehicle["mass_kg"], GRAVITY)
        desired, thrust = thrust_setpoint(force)
        rates = attitude_p(attitude_error(q, desired), (4, 4, 2))
        torques = []
        for i, moment in enumerate(moments):
            torque, ri[i] = rate_pid(rates[i], gyro[i], previous[i], ri[i], dt, 12 * moment, moment, 0, 0.1)
            torques.append(torque)
        previous = gyro
        yield [math.sqrt(s) / cap for s in allocate(vehicle, thrust, *torques)]


def test_hover() -> None:
    from aeroforge.core.fc.hover import hover_force
    from aeroforge.core.sim6 import Sim
    from aeroforge.core.vehicle import GRAVITY

    assert hover_force((1, -2, 3), 2, 10) == (2, -4, -14)
    small = hover_force((1e-6, -1e-13, -0.123456), 2.5, GRAVITY)
    for value, want in zip(small, (2.5e-6, -2.5e-13, -2.5 * (GRAVITY + 0.123456)), strict=True):
        assert math.isclose(value, want, rel_tol=1e-12), (value, want)
    paths = sorted((ROOT / "contracts/core/vehicles").glob("*.json"))
    assert len(paths) >= 2
    for path in paths:
        vehicle = json.loads(path.read_text())
        n = {"quad_x": 4, "hexa_x": 6, "octa_x": 8}[vehicle["frame"]]
        speed = math.sqrt(vehicle["mass_kg"] * GRAVITY / (n * vehicle["prop"]["k_thrust"]))
        sim = Sim(vehicle, seed=17, position=(1, -1, -8), omega=[speed] * n)
        cmd = [speed * 60 / (math.tau * vehicle["motor"]["max_rpm"])] * n
        errors = []
        samples = (sim.sensors() for _ in range(4800))
        commands = _commands(vehicle, samples)
        for tick in range(4800):
            truth = sim.step(cmd)
            cmd = next(commands)
            assert all(0 <= c <= 1 for c in cmd)
            error = math.dist(truth.position, (0, 0, -10))
            assert error < 4, (path, tick, error)
            if tick >= 3600:
                errors.append((error, math.hypot(*truth.velocity)))
        print(path.stem, max(errors), max(v for _, v in errors))
        assert max(e for e, _ in errors) < 1.0
        assert max(v for _, v in errors) < 0.55


if __name__ == "__main__":
    test_hover()
    print("WO13 acceptance: PASS")
