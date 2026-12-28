from aeroforge.core.fc.leg_unit import Point, unit
from aeroforge.core.fc.shorten import shorten


def track(start: Point, end: Point, position: Point, cruise: float, gains: tuple[float, float] = (0.55, 0.95)) -> Point:
    e0 = end[0] - position[0]
    e1 = end[1] - position[1]

    along_gain, side_gain = gains

    if start == end:
        return shorten((along_gain * e0, along_gain * e1), cruise)

    u = unit(start, end)
    along = e0 * u[0] + e1 * u[1]
    side0 = e0 - along * u[0]
    side1 = e1 - along * u[1]

    speed = along_gain * along
    speed = max(-cruise, min(cruise, speed))

    return shorten((speed * u[0] + side_gain * side0, speed * u[1] + side_gain * side1), cruise)
