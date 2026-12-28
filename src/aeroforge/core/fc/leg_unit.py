import math

Point = tuple[float, float]


def unit(start: Point, end: Point) -> Point:
    length = math.dist(start, end)
    if length == 0:
        return (0.0, 0.0)
    return ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
