import math

Point = tuple[float, float]


def shorten(v: Point, limit: float) -> Point:
    length = math.hypot(v[0], v[1])
    if length <= limit:
        return v
    else:
        scale = limit / length
        return (v[0] * scale, v[1] * scale)
