from __future__ import annotations

import math
from aeroforge.core.fc.path_clear import path_clear


def path_length(points: list[tuple[float, float]]) -> float:
    """Calculate the total distance of a path."""
    if not points:
        return 0.0
    total: float = 0.0
    for i in range(len(points) - 1):
        total += math.dist(points[i], points[i + 1])
    return total


def way_home(
    here: tuple[float, float],
    corners: list[tuple[float, float]],
    index: int,
    zones: list[tuple[float, float, float]],
    margin: float = 1.0,
) -> list[tuple[float, float]] | None:
    """
    Select the shortest clear path home from current position.

    Args:
        here: Current position (north, east).
        corners: Mission corners in flight order.
        index: Index of the current corner (corners[:index] flown, corners[index:] remaining).
        zones: Obstacle zones as (north, east, radius) tuples.
        margin: Minimum clearance margin for the path.

    Returns:
        The points of the shortest clear path home, or None if no clear path exists.
    """
    # Option 1: Empty list (straight home)
    path1: list[tuple[float, float]] = []

    # Option 2: Back over flown corners (reversed)
    path2: list[tuple[float, float]] = corners[:index][::-1]

    # Option 3: On over remaining corners
    path3: list[tuple[float, float]] = corners[index:]

    paths: list[list[tuple[float, float]]] = [path1, path2, path3]

    valid_paths: list[list[tuple[float, float]]] = []
    for points in paths:
        full_path: list[tuple[float, float]] = [here] + points + [(0.0, 0.0)]
        if path_clear(full_path, zones, margin):
            valid_paths.append(points)

    if not valid_paths:
        return None

    # Calculate lengths and find shortest
    shortest_points: list[tuple[float, float]] | None = None
    shortest_length: float = float("inf")

    for points in valid_paths:
        length = path_length([here] + points + [(0.0, 0.0)])
        if length < shortest_length:
            shortest_length = length
            shortest_points = points

    return shortest_points
