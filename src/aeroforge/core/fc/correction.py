# correction

"""Accelerometer tilt correction."""

from math import hypot


def corrected_rate(
    q: tuple[float, float, float, float],
    gyro: tuple[float, float, float],
    accel: tuple[float, float, float],
    gain: float,
) -> tuple[float, float, float]:
    """Correct gyro rate based on accelerometer tilt.

    Args:
        q: FRD-to-NED rotation quaternion as (w, x, y, z).
        gyro: Measured body-frame gyro rates (x_dot, y_dot, z_dot).
        accel: Measured specific force in NED frame.
        gain: Correction gain coefficient.

    Returns:
        Corrected body-frame gyro rates.
    """
    # Step 1: Compute measured down m from specific force f (accel is -f)
    # For zero specific force return gyro unchanged.
    norm = hypot(accel[0], accel[1], accel[2])
    if norm == 0.0:
        return gyro

    # Normalized measured down vector in NED, but negative since accel is -f
    # The requirement says "measured down m is negative accel divided by its length"
    # So we want the direction of gravity as sensed. If accel = (0,-3,-4), f=(0,3,4), m=(0, -3/5, -4/5)?
    # Let's re-read: "measured down m is negative accel divided by its length"
    # This means m = -accel / norm. So if accel=(0, -3, -4), m = (0, 0.6, 0.8). Correct.
    m_x = -accel[0] / norm
    m_y = -accel[1] / norm
    m_z = -accel[2] / norm

    # Step 2: For unit FRD-to-NED q=(w,x,y,z), predicted down in body d
    # d_x = 2*(x*z - w*y) -> This corresponds to (x*z - y*w)? The requirement has (xz−wy)
    # Note: q is (w,x,y,z) so quaternion is [w, x, y, z]
    # Formula given: d = (2(xz−wy), 2(yz+wx), 1−2(x²+y²))
    w, x, y, z = q
    d_x = 2 * (x * z - w * y)
    d_y = 2 * (y * z + w * x)
    d_z = 1 - 2 * (x**2 + y**2)

    # Step 3: Correction e is cross product of m and d
    # e = my*dz - mz*dy, mz*dx - mx*dz, mx*dy - my*dx
    e_x = m_y * d_z - m_z * d_y
    e_y = m_z * d_x - m_x * d_z
    e_z = m_x * d_y - m_y * d_x

    # Step 4: Return gyro + gain*e
    rx = gyro[0] + gain * e_x
    ry = gyro[1] + gain * e_y
    rz = gyro[2] + gain * e_z

    return (rx, ry, rz)
