from aeroforge.core.fc.leg_unit import Point, unit
from aeroforge.core.fc.shorten import shorten


def track(start: Point, end: Point, position: Point, cruise: float) -> Point:
    e0 = end[0] - position[0]
    e1 = end[1] - position[1]

    if start == end:
        return shorten((0.55 * e0, 0.55 * e1), cruise)

    u = unit(start, end)
    along = e0 * u[0] + e1 * u[1]
    side0 = e0 - along * u[0]
    side1 = e1 - along * u[1]

    speed = 0.55 * along
    speed = max(-cruise, min(cruise, speed))

    return shorten((speed * u[0] + 0.95 * side0, speed * u[1] + 0.95 * side1), cruise)
