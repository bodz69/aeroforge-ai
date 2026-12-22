from aeroforge.core.fc.cross import cross


def rotate(q: tuple[float, float, float, float], v: tuple[float, float, float]) -> tuple[float, float, float]:
    """Rotate vector v by quaternion q using cross-product based formula.

    Args:
        q: Unit quaternion as (w, x, y, z).
        v: Vector as (vx, vy, vz).

    Returns:
        Rotated vector as (rx, ry, rz).
    """
    w, x, y, z = q
    u = (x, y, z)
    a = cross(u, v)
    b = cross(u, a)
    return (
        v[0] + 2.0 * w * a[0] + 2.0 * b[0],
        v[1] + 2.0 * w * a[1] + 2.0 * b[1],
        v[2] + 2.0 * w * a[2] + 2.0 * b[2],
    )
