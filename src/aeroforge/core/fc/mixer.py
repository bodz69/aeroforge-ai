# mixer

def rotor_column(x: float, y: float, sign: int, kt: float, kq: float) -> tuple[float, float, float, float]:
    """
    Compute the four coefficients for a single rotor column.

    Args:
        x: X-position relative to rotor column center (m).
        y: Y-position relative to rotor column center (m).
        sign: 1 or -1, indicating side of fuselage.
        kt: Thrust coefficient (N/m^2) for the propeller.
        kq: Torque coefficient (N*m^3/s) for the propeller.

    Returns:
        A tuple of four coefficients: (thrust_coeff, roll_coeff, pitch_coeff, yaw_coeff).
        - Thrust is kt.
        - Roll is minus y times kt.
        - Pitch is x times kt.
        - Yaw is sign times kq.

    """
    thrust = kt
    roll = -y * kt
    pitch = x * kt
    yaw = sign * kq
    return (thrust, roll, pitch, yaw)