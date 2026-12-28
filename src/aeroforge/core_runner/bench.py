"""Four seconds of closed-loop response from a trimmed hover on sim6."""

import math
from dataclasses import dataclass
from pathlib import Path

from aeroforge.core import vehicle
from aeroforge.core.fc.controller import Controller
from aeroforge.core.fc.estimate import estimate
from aeroforge.core.fc.inner import inner
from aeroforge.core.fc.measurements import measurements
from aeroforge.core.fc.motors import motors
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import default_params
from aeroforge.core.sim6 import Sim, Wind

QUAD = Path(__file__).resolve().parents[3] / "contracts/core/vehicles/quad_x_2kg.json"
GAINS = {
    "roll": ("RATE_ROLL_P", "ATT_ROLL_P"),
    "pitch": ("RATE_PITCH_P", "ATT_PITCH_P"),
    "altitude": ("VEL_D_P", "POS_D_P"),
}


@dataclass(frozen=True)
class Response:
    over: float
    settle: float
    ripple: float
    calm: float
    unstable: bool
    samples: tuple[float, ...]


def bench(
    loop: str, lag: float, scale: float, fast: float, slow: float, seed: int
) -> Response:
    spec = vehicle.load(QUAD)
    spec["motor"]["tau_s"] = lag
    spec["inertia_kgm2"] = {k: v * scale for k, v in spec["inertia_kgm2"].items()}
    rate, angle = GAINS[loop]
    # The core still uses the nominal file while the simulated airframe has changed.
    controller = Controller(
        vehicle.load(QUAD), {**default_params(), rate: fast, angle: slow}
    )
    s = controller.state
    weight = spec["mass_kg"] * vehicle.GRAVITY
    cmd = motors(spec, weight, (0.0, 0.0, 0.0))
    omega = math.sqrt(weight / (4 * spec["prop"]["k_thrust"]))
    sim = Sim(
        spec, seed, Wind(sigma=0.2), position=(0.0, 0.0, -10.0), omega=[omega] * 4
    )
    s.initialized = True
    s.p[2] = -10.0
    vertical = loop == "altitude"
    target = 2.0 if vertical else 15.0
    values, changes = [], []
    sat = 0
    sim.step(cmd)
    for tick in range(1600):
        readings = [
            Reading(r.t, r.kind, r.values, r.sats, r.fix) for r in sim.sensors()
        ]
        previous = cmd
        if vertical:
            cmd = controller.step(readings, (0.0, 0.0, -12.0), sim.dt)
        else:
            g, a, gps, baro = measurements(readings)
            estimate(s, g, a, gps, baro, sim.dt)
            h = math.radians(target) / 2
            q = (
                math.cos(h),
                math.sin(h) if loop == "roll" else 0.0,
                math.sin(h) if loop == "pitch" else 0.0,
                0.0,
            )
            thrust = weight / max(0.5, 1 - 2 * (s.q[1] ** 2 + s.q[2] ** 2))
            cmd = motors(spec, thrust, inner(s, q, g, controller.moments, sim.dt))
        st = sim.step(cmd)
        sim.log.clear()
        values.append(
            -st.position[2] - 10
            if vertical
            else math.degrees(st.euler[int(loop == "pitch")])
        )
        changes.append(
            sum(abs(x - y) for x, y in zip(cmd, previous, strict=True)) / 4 / sim.dt
        )
        sat += max(cmd) >= 0.999 or min(cmd) <= 0.001
    last = max(
        (i for i, v in enumerate(values) if abs(v - target) > 0.05 * target), default=-1
    )
    tail = changes[last + 2 :]
    return Response(
        max(0.0, 100 * (max(values) / target - 1)),
        (last + 2) * sim.dt,
        max(values[-400:]) - min(values[-400:]),
        sum(tail) / len(tail) if tail else math.inf,
        sat > 400 or max(map(abs, values)) > 4 * target or st.landed,
        tuple(values),
    )


def limits(loop: str) -> tuple[float, float]:
    return (3.0, 1.25) if loop == "altitude" else (1.0, 0.76)


def trials(
    loop: str, lag: float, scale: float, fast: float, slow: float
) -> tuple[float, float, float, bool]:
    runs = [bench(loop, lag, scale, fast, slow, seed) for seed in (11, 22, 33)]
    return (
        max(b.over for b in runs),
        max(b.settle for b in runs),
        max(b.calm for b in runs),
        any(b.unstable for b in runs),
    )
