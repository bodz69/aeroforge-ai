import math


def leg_distance(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    """Calculate the shortest distance from point c to the straight segment from a to b.

    Args:
        a: The coordinates of the starting point of the segment.
        b: The coordinates of the ending point of the segment.
        c: The coordinates of the point to measure distance from.

    Returns:
        The shortest distance from point c to the segment defined by a and b.
    """
    dn = b[0] - a[0]
    de = b[1] - a[1]
    square = dn * dn + de * de

    if square == 0:
        return math.dist(a, c)

    f = ((c[0] - a[0]) * dn + (c[1] - a[1]) * de) / square
    f = max(0.0, min(1.0, f))

    return math.dist((a[0] + f * dn, a[1] + f * de), c)
