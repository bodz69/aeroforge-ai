# mixer
from typing import Any

import aeroforge.core.fc.geometry as geometry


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


def allocation_matrix(vehicle: dict[str, Any]) -> list[list[float]]:
    """
    Build the 4 x n allocation matrix for a vehicle configuration.

    Args:
        vehicle: A dictionary with keys 'frame', 'arm_length_m', and 'prop'.
                  'frame' is one of 'quad_x', 'hexa_x', 'octa_x'.
                  'prop' contains 'k_thrust' and 'k_torque'.

    Returns:
        A list of four rows, each row being a list of length n where:
          - Row 0: thrust contributions from each rotor
          - Row 1: roll (torque about x) contributions
          - Row 2: pitch (torque about y) contributions
          - Row 3: yaw (torque about z) contributions
    """
    n_map = {'quad_x': 4, 'hexa_x': 6, 'octa_x': 8}
    n = n_map[vehicle['frame']]
    
    arm_length_m = vehicle['arm_length_m']
    k_thrust = vehicle['prop']['k_thrust']
    k_torque = vehicle['prop']['k_torque']
    
    # Get rotor positions (x, y) and signs for this n
    positions = geometry.rotor_positions(n, arm_length_m)
    signs = geometry.spin_signs(n)
    
    matrix = [[0.0] * n for _ in range(4)]
    
    for i in range(n):
        x, y = positions[i]
        sign = signs[i]
        coeffs = rotor_column(x, y, sign, k_thrust, k_torque)
        # coeffs are (thrust, roll, pitch, yaw)
        thrust_coeff, roll_coeff, pitch_coeff, yaw_coeff = coeffs
        
        matrix[0][i] = thrust_coeff
        matrix[1][i] = roll_coeff
        matrix[2][i] = pitch_coeff
        matrix[3][i] = yaw_coeff
        
    return matrix
  