"""Visibility graph for the buffered circular zones in §6.1."""

import math
from heapq import heappop, heappush

from aeroforge.research.taskbank import Row
from aeroforge.skills.geometry import Point, distance


def clear(a: Point, b: Point, zones: list[Row]) -> bool:
    return all(distance(a, b, z) >= z["radius_m"] + 2 for z in zones)


def _vertices(zone: Row) -> list[Point]:
    radius = (zone["radius_m"] + 3) / math.cos(math.pi / 16)
    return [(zone["north_m"] + radius * math.cos(i * math.tau / 16),
             zone["east_m"] + radius * math.sin(i * math.tau / 16)) for i in range(16)]


def shortest_path(start: Point, goal: Point, zones: list[Row]) -> tuple[list[Point], float]:
    """Return intermediate vertices (excluding both endpoints) and total length in metres."""
    if any(distance(p, p, z) < z["radius_m"] + 3 for p in (start, goal) for z in zones):
        raise ValueError("Endpoint inside inflated zone")
    if clear(start, goal, zones):
        return [], math.dist(start, goal)

    vertices = [start, goal, *(v for zone in zones for v in _vertices(zone))]
    best = {0: 0.0}
    previous: dict[int, int] = {}
    queue = [(0.0, 0)]
    while queue:
        length, i = heappop(queue)
        if length > best[i]:
            continue
        if i == 1:
            bends = []
            while previous[i] != 0:
                i = previous[i]
                bends.append(vertices[i])
            return bends[::-1], length
        for j, target in enumerate(vertices):
            cost = length + math.dist(vertices[i], target)
            if cost < best.get(j, math.inf) and clear(vertices[i], target, zones):
                previous[j], best[j] = i, cost
                heappush(queue, (cost, j))
    raise ValueError("No clear path to goal")
