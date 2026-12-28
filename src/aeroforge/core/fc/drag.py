from aeroforge.core.fc.rotation import rotate
from aeroforge.core.vehicle import GRAVITY


def measured_drag(q: tuple[float, float, float, float], accel: tuple[float, float, float]) -> tuple[float, float]:
    """Calculate air drag by projecting the net force onto the rotor thrust axis.

    Args:
        q: Attitude from body to NED as a quaternion (w, x, y, z).
        accel: Measured acceleration in NED, m/s².

    Returns:
        A tuple of the two force components perpendicular to the rotor thrust axis.
    """
    # 1. Calculate the net force by subtracting gravity from the measured acceleration.
    force = (accel[0], accel[1], accel[2] - GRAVITY)

    # 2. Rotate the vertical axis vector (0, 0, 1) using the attitude quaternion.
    axis = rotate(q, (0.0, 0.0, 1.0))

    # 3. Calculate the component of force along the rotor thrust axis.
    along = force[0] * axis[0] + force[1] * axis[1] + force[2] * axis[2]

    # 4. Return the two components of force perpendicular to the thrust axis.
    return (force[0] - along * axis[0], force[1] - along * axis[1])
