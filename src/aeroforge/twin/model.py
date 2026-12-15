"""Quasi-steady multirotor model from OPEN_SKILLS_AND_DELIVERY_TWIN §5.1."""

import math
from itertools import pairwise

from aeroforge.research.taskbank import Row
from aeroforge.skills.geometry import Point


def point(row: Row) -> Point:
    return row["north_m"], row["east_m"]


def wind_vector(inputs: Row) -> Point:
    wind = inputs["wind"]
    return wind["north_mps"], wind["east_mps"]


def cruise_power(uav: Row) -> float:
    """Induced power in W scales as power_w * (1 + payload_kg / mass_kg) ** 1.5."""
    return float(uav["power_w"] * (1 + uav["payload_kg"] / uav["mass_kg"]) ** 1.5)


def ground_speed(airspeed: float, wind: Point, track: Point) -> float:
    """For unit track u, speed = w·u + sqrt(v² - |w|² + (w·u)²) in m/s."""
    magnitude = math.hypot(*wind)
    if magnitude >= airspeed:
        raise ValueError("Wind magnitude must be less than airspeed")
    along = math.sumprod(wind, track)
    return along + math.sqrt(airspeed**2 - magnitude**2 + along**2)


def leg_time(start: Point, end: Point, airspeed: float, wind: Point) -> float:
    """Leg time in seconds = horizontal distance / ground speed."""
    length = math.dist(start, end)
    unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length) if length else (0., 0.)
    return length / ground_speed(airspeed, wind, unit)


def leg_energy(start: Point, end: Point, uav: Row, wind: Point) -> float:
    """Leg energy in Wh = P * t / 3600."""
    return cruise_power(uav) * leg_time(start, end, uav["cruise_airspeed_mps"], wind) / 3600


def landing_energy(uav: Row) -> float:
    """At 1 m/s descent, landing energy in Wh = P * alt_m / 3600."""
    return cruise_power(uav) * float(uav["alt_m"]) / 3600


def usable_energy(uav: Row) -> float:
    """Usable Wh = battery_wh * soc_pct / 100 - battery_wh * reserve_pct / 100."""
    capacity = float(uav["battery_wh"])
    return capacity * float(uav["soc_pct"]) / 100 - capacity * float(uav["reserve_pct"]) / 100


def route_energy(waypoints: list[Row], inputs: Row) -> float:
    """Sum cruise Wh from the airborne position and add one landing."""
    uav, wind = inputs["uav"], wind_vector(inputs)
    path = [point(uav), *map(point, waypoints)]
    return sum(leg_energy(a, b, uav, wind) for a, b in pairwise(path)) + landing_energy(uav)
