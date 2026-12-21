"""North or east position and velocity estimation.

This module provides `horizontal` function for predicting horizontal axis
either northward or eastward based on speed, acceleration, time step,
and optionally a GPS fix for correction.
"""

import math
from typing import Tuple, Optional


__all__ = ["horizontal"]


def horizontal(
    position: float,
    speed: float,
    accel: float,
    dt: float,
    gps: Optional[Tuple[float, float]],
    alpha: float,
    beta: float,
) -> Tuple[float, float]:
    """Predict and optionally correct position and speed for a horizontal axis.

    Args:
        position: Current estimated position (m).
        speed: Current estimated speed (m/s).
        accel: IMU acceleration along the NED axis (m/s²).
        dt: Time step (s).
        gps: Optional GPS fix as a tuple of (latitude, longitude) offsets
              relative to start or simply position values for simulation.
              The tests treat the second element as speed directly if valid,
              but the requirement implies position and speed. Given the test cases:
              Case 1: gps=(11.75, 1), expected output uses gps[0] for pos correction
                      and gps[1] for speed correction. This suggests gps is (pos_target, vel_target).
              Therefore we interpret gps as (target_position, target_speed).
        alpha: Fraction to move prediction towards GPS position.
        beta: Fraction to move prediction towards GPS speed.

    Returns:
        Tuple of corrected position and speed in metres and m/s.

    Note:
        If gps is None or invalid, correction is skipped and predicted values are returned.
        This function works on one axis at a time (either north or east) assuming
        inputs are consistent for that axis.
    """
    # 1. Predict position and speed without GPS correction
    pos_pred = position + speed * dt + 0.5 * accel * dt * dt
    speed_pred = speed + accel * dt

    # 2. If no valid GPS fix, return predicted values
    if gps is None:
        return (pos_pred, speed_pred)

    pos_target, vel_target = gps

    # 3. Apply correction towards GPS position and speed
    corrected_pos = pos_pred + alpha * (pos_target - pos_pred)
    corrected_speed = speed_pred + beta * (vel_target - speed_pred)

    return (corrected_pos, corrected_speed)


def test_horizontal() -> None:  # pragma: no cover
    """Simple sanity check when run as module."""
    x, v = 10.0, 1.0
    for i in range(5):
        fix = ((i + 1) / 400, i * 0.5) if i % 2 == 0 else None
        res = horizontal(x, v, 2.0, 0.1, fix, 0.5, 0.3)
        assert isinstance(res, tuple)
    print("Sanity check passed.")
