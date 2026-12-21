"""Barometric altitude and vertical speed correction."""
from __future__ import annotations


def vertical(
    height: float,
    speed: float,
    accel: float,
    dt: float,
    baro: float | None,
    alpha: float,
    beta: float,
) -> tuple[float, float]:
    """Predict and correct altitude and vertical speed using IMU and optional barometer.

    Args:
        height: Current altitude (positive up).
        speed: Current vertical speed (positive up).
        accel: Gravity-compensated upward acceleration from IMU.
        dt: Time step in seconds.
        baro: Latest barometric reading, or None to skip correction.
        alpha: Correction factor for height based on barometer.
        beta: Correction factor for speed based on barometer (inverse seconds).

    Returns:
        Tuple of (corrected_height, corrected_speed).

    Implementation:
        1. Predict height: h_pred = h + v * dt + 0.5 * a * dt^2
        2. Predict speed: v_pred = v + a * dt
        3. If baro is None, return (h_pred, v_pred).
        4. Else residual = baro - h_pred.
           Return (h_pred + alpha * residual, v_pred + beta * residual).
    """
    # Kinematic prediction
    predicted_height = height + speed * dt + 0.5 * accel * dt * dt
    predicted_speed = speed + accel * dt

    if baro is None:
        return predicted_height, predicted_speed

    residual = baro - predicted_height
    corrected_height = predicted_height + alpha * residual
    corrected_speed = predicted_speed + beta * residual

    return corrected_height, corrected_speed
