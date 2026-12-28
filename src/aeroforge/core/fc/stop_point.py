import math

Point = tuple[float, float, float]


def stop_point(position: Point, velocity: Point, brake: float) -> Point | None:
    speed = math.hypot(velocity[0], velocity[1])
    if speed <= 3.5:
        return None
    k = speed / (2.0 * brake)
    return (position[0] + k * velocity[0], position[1] + k * velocity[1], position[2])
