from aeroforge.core.fc.leg_distance import leg_distance


def path_clear(path: list[tuple[float, float]], zones: list[tuple[float, float, float]], margin: float = 1.0) -> bool:
    """Check if a path is clear of all zones.

    Args:
        path: A list of (north, east) coordinates defining the path segments.
        zones: A list of (north, east, radius) tuples defining the zones.
        margin: A float value added to the zone radius for clearance calculation. Defaults to 1.0.

    Returns:
        True if the path is clear of all zones, False otherwise.
    """
    for i in range(len(path) - 1):
        a = path[i]
        b = path[i + 1]
        for zone in zones:
            if leg_distance(a, b, (zone[0], zone[1])) < zone[2] + margin:
                return False
    return True
