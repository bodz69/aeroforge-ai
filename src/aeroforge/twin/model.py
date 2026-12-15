"""Quasi-steady multirotor model from OPEN_SKILLS_AND_DELIVERY_TWIN §5.1."""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from aeroforge.research.taskbank import Row
from aeroforge.skills.geometry import Point

# U7-T3 median acceleration/deceleration delay. Frozen charge v1 uses zero.
DELIVERY_LAG_S = 2.68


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


def leg_time(start: Point, end: Point, airspeed: float, wind: Point, leg_lag_s: float = 0.) -> float:
    """Each nonzero segment starts with a stationary delay at cruise power."""
    if not math.isfinite(leg_lag_s) or leg_lag_s < 0:
        raise ValueError("Invalid leg lag")
    length = math.dist(start, end)
    unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length) if length else (0., 0.)
    return length / ground_speed(airspeed, wind, unit) + (leg_lag_s if length else 0.)


def leg_energy(start: Point, end: Point, uav: Row, wind: Point, leg_lag_s: float = 0.) -> float:
    """Leg energy in Wh = P * t / 3600."""
    return cruise_power(uav) * leg_time(start, end, uav["cruise_airspeed_mps"], wind, leg_lag_s) / 3600


def landing_energy(uav: Row) -> float:
    """At 1 m/s descent, landing energy in Wh = P * alt_m / 3600."""
    return cruise_power(uav) * float(uav["alt_m"]) / 3600


def usable_energy(uav: Row) -> float:
    """Usable Wh = battery_wh * soc_pct / 100 - battery_wh * reserve_pct / 100."""
    capacity = float(uav["battery_wh"])
    return capacity * float(uav["soc_pct"]) / 100 - capacity * float(uav["reserve_pct"]) / 100


def route_energy(waypoints: list[Row], inputs: Row, leg_lag_s: float = 0.) -> float:
    """Sum cruise Wh from the airborne position and add one landing."""
    uav, wind = inputs["uav"], wind_vector(inputs)
    path = [point(uav), *map(point, waypoints)]
    return sum(leg_energy(a, b, uav, wind, leg_lag_s) for a, b in pairwise(path)) + landing_energy(uav)


@dataclass(frozen=True)
class Phase:
    """Constant draw and linear motion to a horizontal and vertical endpoint."""
    mode: str
    seconds: float
    power_w: float
    end: Point
    alt_m: float
    event: str = ""


def delivery_phases(route: Row, inputs: Row, leg_lag_s: float = DELIVERY_LAG_S) -> Iterator[Phase]:
    """Start airborne. Hover approximates cruise power until the parcel is released."""
    if not math.isfinite(leg_lag_s) or leg_lag_s < 0:
        raise ValueError("Invalid leg lag")
    stops = route.get("stops")
    if not isinstance(stops, list) or not 1 <= len(stops) <= 6:
        raise ValueError("Invalid stops")
    legs = route.get("waypoints_per_leg", [])
    if legs == []:
        legs = [[] for _ in range(len(stops) + 1)]
    if not isinstance(legs, list) or len(legs) != len(stops) + 1:
        raise ValueError("Expected one bend list per leg including return")
    uav, wind = inputs["uav"], wind_vector(inputs)
    alt, speed = uav["alt_m"], uav["cruise_airspeed_mps"]
    drops = {d["id"]: d for d in inputs["drops"]}
    stations = {s["id"]: s for s in inputs["stations"]}
    if len(drops) != len(inputs["drops"]) or len(stations) != len(inputs["stations"]):
        raise ValueError("Ambiguous stop ID")
    position = point(inputs["depot"])
    for i, bends in enumerate(legs):
        kind, target = "DEPOT", inputs["depot"]
        if i < len(stops):
            stop = stops[i]
            if not isinstance(stop, dict) or not isinstance(stop.get("id"), str):
                raise ValueError("Invalid stop")
            kind = stop.get("type", "")
            if kind == "DROP" and stop["id"] in drops:
                target = drops[stop["id"]]
            elif kind == "CHARGE" and stop["id"] in stations and i and stops[i - 1]["type"] == "DROP":
                target = stations[stop["id"]]
            else:
                raise ValueError("Unknown, repeated or misplaced stop")
        if not isinstance(bends, list) or len(bends) > 3 or any(
            not isinstance(p, dict) or any(type(p.get(k)) not in (int, float) or not -200 <= p[k] <= 200
                                           for k in ("north_m", "east_m")) for p in bends
        ):
            raise ValueError("Invalid bends")
        power = cruise_power({**uav, "payload_kg": sum(d["payload_kg"] for d in drops.values())})
        for end in [*map(point, bends), point(target)]:
            if position == end:
                continue
            duration = leg_time(position, end, speed, wind)
            if leg_lag_s:
                yield Phase("LAG", leg_lag_s, power, position, alt)
            yield Phase("CRUISE", duration, power, end, alt)
            position = end
        if kind == "DROP":
            yield Phase("DROP", inputs["drop_time_s"], power, position, alt, f"DROP {target['id']}")
            del drops[target["id"]]
        else:
            yield Phase("LAND", alt, power, position, 0.)
            if kind == "CHARGE":
                yield Phase("CHARGE", inputs["charge_time_s"], 0., position, 0., f"CHARGE {target['id']}")
                yield Phase("CLIMB", alt, power, position, alt)
