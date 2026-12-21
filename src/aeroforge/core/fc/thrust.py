"""
WO5 Thrust vector to attitude and collective.

Provides `thrust_setpoint(force)`, which computes the shortest quaternion rotation
from NED down axis to the desired body thrust direction, along with collective T.
"""
import math


def thrust_setpoint(
    force: tuple[float, float, float]
) -> tuple[tuple[float, float, float, float], float]:
    """
    Compute thrust setpoint quaternion and collective magnitude.

    Args:
        force: Commanded NED force in newtons (Fx, Fy, Fz).

    Returns:
        (quaternion, T) where quaternion = (w, x, y, z) representing the FRD-to-NED unit attitude,
        and T is the collective magnitude (non-negative).

    For zero force, returns identity quaternion (1, 0, 0, 0) and T=0.
    For non-zero force, computes:
      - T = sqrt(Fx^2 + Fy^2 + Fz^2)
      - d = (-Fx/T, -Fy/T, -Fz/T)  # desired body down axis
      - w = sqrt((1 + d_z)/2)
      - v_vec = (-d_y, d_x, 0) / (2 * w)
      Returns ((w, x, y, z), T).
    """
    if force == (0.0, 0.0, 0.0):
        return ((1.0, 0.0, 0.0, 0.0), 0.0)

    # Collective magnitude
    T = math.sqrt(force[0]**2 + force[1]**2 + force[2]**2)

    # Desired body down axis d = -force / T (NED up is positive Z in FRD)
    d_x = -force[0] / T
    d_y = -force[1] / T
    d_z = -force[2] / T

    # w from scalar part of shortest rotation to d
    w = math.sqrt((1.0 + d_z) / 2.0)

    # Vector part v_vec = (-d_y, d_x, 0) / (2w)
    # Avoid division by zero for tiny forces; handled by T check above.
    two_w = 2.0 * w
    x_part = -d_y / two_w
    y_part = d_x / two_w
    z_part = 0.0

    return ((w, x_part, y_part, z_part), T)
