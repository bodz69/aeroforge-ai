"""Half-second integration of a fixed track with optional seeded disturbances."""

import csv
import math
from dataclasses import dataclass
from io import StringIO
from random import Random

from aeroforge.research.taskbank import Row
from aeroforge.twin import model
from aeroforge.twin.verify import verify

DT = 0.5


@dataclass(frozen=True)
class Disturbance:
    seed: int
    wind_sigma_mps: float = 1.0
    power_sigma_frac: float = .05


def _gust(previous: float, dt: float, sigma: float, rng: Random) -> float:
    """Exact OU transition with a two-second correlation time and stationary SD sigma."""
    decay = math.exp(-dt / 2)
    return decay * previous + sigma * math.sqrt(1 - decay**2) * rng.gauss(0, 1)


def simulate(route: list[Row] | Row, inputs: Row, disturbance: Disturbance | None = None) -> str:
    """Return CSV, clipping steps at each waypoint, touchdown and battery exhaustion."""
    waypoints = route["waypoints"] if isinstance(route, dict) else route
    uav, wind = inputs["uav"], model.wind_vector(inputs)
    airspeed, power = uav["cruise_airspeed_mps"], model.cruise_power(uav)
    model.ground_speed(airspeed, wind, (1., 0.))
    capacity = uav["battery_wh"]
    initial = capacity * uav["soc_pct"] / 100
    charge, altitude, position = initial, uav["alt_m"], model.point(uav)
    targets = list(map(model.point, reversed(waypoints)))
    rng = Random(disturbance.seed if disturbance else 0)
    gust_n = gust_e = time = spent = 0.0
    variable_power = disturbance is not None and disturbance.power_sigma_frac != 0
    stream = StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("t_s", "north_m", "east_m", "alt_m", "soc_wh", "soc_pct", "mode", "ground_speed_mps"))

    while True:
        # A tiny residual after an exact multiple of DT must not create duplicate timestamps.
        while targets and math.dist(targets[-1], position) < 1e-10:
            position = targets.pop()
        if charge <= 0 or (not targets and altitude <= 0):
            mode = "DEPLETED" if charge <= 0 else "LANDED"
            writer.writerow((time, *position, altitude, charge, 100 * charge / capacity, mode, 0))
            return stream.getvalue()
        draw = power
        if disturbance:
            draw *= max(0., 1 + rng.gauss(0, disturbance.power_sigma_frac))
        speed = 0.0
        if targets:
            goal = targets[-1]
            length = math.dist(position, goal)
            unit = ((goal[0] - position[0]) / length, (goal[1] - position[1]) / length)
            speed = model.ground_speed(airspeed, (wind[0] + gust_n, wind[1] + gust_e), unit)
            remaining = length / speed
        else:
            remaining = altitude  # vertical descent at 1 m/s
        mode = "CRUISE" if targets else "LAND"
        writer.writerow((time, *position, altitude, charge, 100 * charge / capacity, mode, speed))
        battery_time = charge * 3600 / draw if draw else math.inf
        dt = min(DT, remaining, battery_time)
        if targets:
            position = goal if dt == remaining else (
                position[0] + dt * speed * unit[0], position[1] + dt * speed * unit[1],
            )
        else:
            altitude -= dt
        time += dt
        # Integrate constant power against elapsed time to avoid cumulative rounding at reserve.
        spent = spent + draw * dt / 3600 if variable_power else power * time / 3600
        charge = 0.0 if dt == battery_time else max(0., initial - spent)
        if disturbance:
            gust_n = _gust(gust_n, dt, disturbance.wind_sigma_mps, rng)
            gust_e = _gust(gust_e, dt, disturbance.wind_sigma_mps, rng)


def robustness(route: Row | list[Row], inputs: Row, n: int = 20, seed: int = 0) -> float:
    """Fraction of successful disturbed replays. Lost track authority counts as failure."""
    if n <= 0:
        raise ValueError("Need at least one replay")
    target = route.get("station_id") if isinstance(route, dict) else inputs.get("station_id")
    if isinstance(route, list) and route and target is None:
        target = next((s["id"] for s in inputs["stations"] if model.point(s) == model.point(route[-1])), None)
    successes = 0
    for i in range(n):
        try:
            log = simulate(route, inputs, Disturbance(seed + i))
        except ValueError:
            continue
        successes += verify(log, inputs, target)["verdict"] == "PASS"
    return successes / n
