from __future__ import annotations

from typing import List, Tuple


def advance_waypoint(
    waypoints: List[Tuple[float, float, float]],
    index: int,
    position: Tuple[float, float, float],
    radius: float
) -> int:
    """
    Advance the waypoint if within radius.
    
    Args:
        waypoints: List of NED coordinates (m).
        index: Current waypoint index.
        position: Current estimated position in NED.
        radius: Non-negative advance threshold.
    
    Returns:
        index + 1 if distance <= radius else index.
    """
    # Check for finished mission
    len_wp = len(waypoints)
    if index >= len_wp:
        return index
    
    wp = waypoints[index]
    
    # Compute Euclidean distance squared (avoid sqrt overhead)
    dx, dy, dz = (
        position[0] - wp[0],
        position[1] - wp[1],
        position[2] - wp[2]
    )
    dist_sq = dx * dx + dy * dy + dz * dz
    
    r_sq = radius * radius
    if dist_sq <= r_sq:
        return index + 1
    else:
        return index
    # End of implementation.