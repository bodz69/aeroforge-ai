"""
Convert commanded inertial acceleration to thrust force using only sensor feedback.

This module provides the hover_force function that subtracts gravity from the
inertial acceleration command and converts to thrust force in NED coordinates.
"""

from __future__ import annotations


def hover_force(
    accel: tuple[float, float, float],
    mass: float,
    gravity: float,
) -> tuple[float, float, float]:
    """Convert commanded inertial acceleration to thrust force.

    Args:
        accel: Commanded inertial acceleration in NED (m/s²).
        mass: Vehicle mass in kg.
        gravity: Gravitational acceleration (m/s²).

    Returns:
        Thrust force in NED (N).
    """
    return (
        accel[0] * mass,
        accel[1] * mass,
        accel[2] * mass - gravity * mass,
    )
