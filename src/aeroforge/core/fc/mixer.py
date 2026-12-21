# mixer
from typing import Any
import math

import aeroforge.core.fc.geometry as geometry
from aeroforge.core.fc.linalg import invert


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


def allocate(vehicle: dict[str, Any], thrust: float, tx: float, ty: float, tz: float) -> list[float]:
    """
    Allocate rotor speeds squared to satisfy the requested wrench.

    Args:
        vehicle: A dictionary describing the vehicle (frame, motor specs, etc.).
        thrust: The desired total thrust in Newtons.
        tx: The desired roll moment (torque) in N*m.
        ty: The desired pitch moment (torque) in N*m.
        tz: The desired yaw moment (torque) in N*m.

    Returns:
        A list of n values, where each value is the squared speed of a rotor,
        clamped to the range [0, s_max] where s_max = (max_rpm * 2pi/60)^2.
    """
    # Step 1: Build the allocation matrix M
    m = allocation_matrix(vehicle)
    n = len(m[0])  # Number of rotors
    
    # The wrench w = [thrust, tx, ty, tz]
    w = [thrust, tx, ty, tz]
    
    # Step 2: Compute G = M * M^T (4x4 matrix)
    # G[i][j] = sum_k M[i][k] * M[j][k]
    g_matrix = [[0.0] * 4 for _ in range(4)]
    for k in range(n):
        for i in range(4):
            for j in range(4):
                g_matrix[i][j] += m[i][k] * m[j][k]
    
    # Step 3: Compute y = invert(G) * w
    # y is a list of 4 numbers.
    # We need to solve the linear system G * y = w, but using our invert function.
    g_inverse = invert(g_matrix)
    y = [sum(g_inverse[i][k] * w[k] for k in range(4)) for i in range(4)]
    
    # Step 5: Compute s_i = sum_r M[r][i] * y[r] (this is equivalent to the transpose product)
    # s_i represents the squared speed for rotor i.
    s = []
    for i in range(n):
        val = sum(m[r][i] * y[r] for r in range(4))
        s.append(val)
    
    # Step 6: Clip every s_i to [0, s_max]
    s_max = (vehicle['motor']['max_rpm'] * 2 * math.pi / 60) ** 2
    return [clip(s_val, 0, s_max) for s_val in s]


def clip(value: float, min_val: float, max_val: float) -> float:
    """Clip a value to a given range."""
    if value < min_val:
        return min_val
    if value > max_val:
        return max_val
    return value
