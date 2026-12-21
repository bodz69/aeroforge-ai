"""Complementary filter for attitude estimation using gyro and accelerometer."""

import math
from aeroforge.core.fc.correction import corrected_rate


def complementary(
    q: tuple[float, float, float, float],
    gyro: tuple[float, float, float],
    accel: tuple[float, float, float],
    dt: float,
    gain: float,
) -> tuple[float, float, float, float]:
    """
    Update attitude quaternion using a complementary filter.

    Parameters
    ----------
    q : tuple of 4 floats
        The current quaternion (w, x, y, z).
    gyro : tuple of 3 floats
        Gyroscope measurements in rad/s.
    accel : tuple of 3 floats
        Accelerometer measurements in m/s^2.
    dt : float
        Time step in seconds.
    gain : float
        Filter gain for accelerometer feedback.

    Returns
    -------
    tuple of 4 floats
        The updated normalized quaternion.
    """
    w, x, y, z = q
    gx, gy, gz = gyro
    ax, ay, az = accel

    # Compute corrected rate from gyro and accel
    c_rate_x, c_rate_y, c_rate_z = corrected_rate(q, gyro, accel, gain)

    h = 0.5 * dt

    # Quaternion update with h*dt/2 factor (implemented directly as h since h already includes 0.5*dt)
    # However, per spec: use half the time step in all four components.
    # The spec defines h = 0.5 * dt, and then says "use half the time step in all four components".
    # This implies using h/2? But the example uses h = 0.5*dt and applies it directly.
    # Let's stick to the formula given: w + h*(-x*a - y*b - z*c), etc.
    w_new = w + h * (-x * c_rate_x - y * c_rate_y - z * c_rate_z)
    x_new = x + h * (w * c_rate_x + y * c_rate_z - z * c_rate_y)
    y_new = y + h * (w * c_rate_y + z * c_rate_x - x * c_rate_z)
    z_new = z + h * (w * c_rate_z + x * c_rate_y - y * c_rate_x)

    norm = math.hypot(w_new, x_new, y_new, z_new)
    if norm == 0:
        return (1.0, 0.0, 0.0, 0.0)
    return (w_new / norm, x_new / norm, y_new / norm, z_new / norm)

