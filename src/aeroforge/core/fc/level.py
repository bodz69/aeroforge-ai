import math

Quat = tuple[float, float, float, float]


def level(q: Quat, residual: tuple[float, float], gain: float) -> Quat:
    """Turn the attitude by a speed error.

    Args:
        q: The current attitude quaternion (w, x, y, z).
        residual: The speed error north and east (residual[0] is east, residual[1] is north).
        gain: The gain for the correction.

    Returns:
        The new attitude quaternion after applying the correction.
    """
    a = 0.5 * gain * residual[1]
    b = -0.5 * gain * residual[0]
    w, x, y, z = q
    n = (w - a * x - b * y, x + a * w + b * z, y + b * w - a * z, z + a * y - b * x)
    size = math.hypot(n[0], n[1], n[2], n[3])
    return (n[0] / size, n[1] / size, n[2] / size, n[3] / size)
