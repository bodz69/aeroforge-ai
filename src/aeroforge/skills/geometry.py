"""Planar distances in metres from home, including the automatic return leg."""

import math

from aeroforge.research.taskbank import Row

type Point = tuple[float, float]


def closed_path(mission: Row) -> list[Point]:
    return [(0, 0), *((p["north_m"], p["east_m"]) for p in mission["waypoints"]), (0, 0)]


def distance(a: Point, b: Point, zone: Row) -> float:
    """Minimum distance to the finite segment, including a zero-length leg."""
    x, y = zone["north_m"] - a[0], zone["east_m"] - a[1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_sq = dx * dx + dy * dy
    t = max(0.0, min(1.0, (x * dx + y * dy) / length_sq)) if length_sq else 0.0
    return math.hypot(x - t * dx, y - t * dy)
