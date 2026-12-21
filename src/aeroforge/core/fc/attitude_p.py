"""Desired body rates from sensor-derived attitude errors.

This module provides the proportional control law for converting attitude errors
to desired angular velocities (body rates) using sensor-derived feedback.

It implements a pure mathematical relationship: `output = gain * error`.
There is no cross-coupling between axes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable


def attitude_p(
    error: tuple[float, float, float],
    gains: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Compute desired body rates for roll, pitch, and yaw.

    Multiply each axis's attitude error by its corresponding proportional gain
    (units: inverse seconds). The result is the desired angular velocity in rad/s.

    Args:
        error: A tuple of attitude errors (roll_error, pitch_error, yaw_error) in radians.
            These are derived from sensor feedback (estimated vs requested attitude).
        gains: A tuple of proportional gains for roll, pitch, and yaw respectively.
            Units are rad/(s*rad) which simplifies to 1/s.

    Returns:
        A tuple of desired body rates (roll_rate, pitch_rate, yaw_rate) in rad/s.

    Example:
        >>> attitude_p((0.1, -0.2, 0.3), (4, 5, 2))
        (0.4, -1.0, 0.6)

    Note:
        This function operates strictly on a per-axis basis. There is no coupling
        between axes. Signs are preserved, and small signals are handled according to
        standard floating-point arithmetic.
    """
    # Unpack inputs
    roll_error, pitch_error, yaw_error = error
    roll_gain, pitch_gain, yaw_gain = gains

    # Compute outputs element-wise
    desired_roll_rate = roll_error * roll_gain
    desired_pitch_rate = pitch_error * pitch_gain
    desired_yaw_rate = yaw_error * yaw_gain

    return (desired_roll_rate, desired_pitch_rate, desired_yaw_rate)


def main() -> None:
    """Entry point for manual testing."""
    if __name__ == "__main__":  # type: ignore[no-untyped-call]
        test_cases = [
            ((0.1, -0.2, 0.3), (4, 5, 2), (0.4, -1.0, 0.6)),
            ((-1, 0, 1), (0, 4, 0), (0.0, 0.0, 0.0)),
            ((-1e-13, 0, -0.9), (3, 2, 0.5), (-3e-13, 0.0, -0.45)),
            ((0, 1.5, 0), (1, 3, 5), (0.0, 4.5, 0.0)),
        ]

        for error, gains, expected in test_cases:
            result = attitude_p(error, gains)
            print(f"Error: {error}, Gains: {gains} -> Result: {result}")
            if result == expected:
                print("  Match!")
            else:
                print(f"  Expected: {expected}, Mismatch!")


if __name__ == "__main__":
    main()