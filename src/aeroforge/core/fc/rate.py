#!/usr/bin/env python3
"""Single-axis body rate PID controller."""

from __future__ import annotations

import math


def rate_pid(
    target: float, 
    measured: float, 
    previous: float, 
    integral: float, 
    dt: float, 
    kp: float, 
    ki: float, 
    kd: float, 
    limit: float
) -> tuple[float, float]:
    """
    Calculate a single-axis body rate PID control torque.
    
    Args:
        target: Desired body rate (rad/s).
        measured: Current sensor reading of body rate (rad/s).
        previous: Previous sensor reading of body rate (rad/s).
        integral: Accumulated integral term from previous step (N m s).
        dt: Time delta since last step (s), assumed > 0.
        kp: Proportional gain.
        ki: Integral gain.
        kd: Derivative gain.
        limit: Clamping limit for the integral term (N m).
    
    Returns:
        A tuple of (control_torque, clamped_integral_torque) in N m.
    """
    # 1. Error is target body rate minus current gyro rate
    error = target - measured
    
    # 2. Update integral term and clamp to limit
    new_integral = integral + ki * error * dt
    if new_integral > limit:
        clamped_integral = limit
    elif new_integral < -limit:
        clamped_integral = -limit
    else:
        clamped_integral = new_integral
    
    # 3. Derivative torque is minus kd times the change in gyro rate divided by dt
    derivative_torque = -kd * (measured - previous) / dt
    
    # 4. Calculate total control torque and return tuple
    control_torque = kp * error + clamped_integral + derivative_torque
    
    return (control_torque, clamped_integral)


if __name__ == "__main__":
    # Simple sanity check using the example from the spec
    result = rate_pid(2, 1, 0.5, 0.09, 0.1, 0.4, 0.2, 0.01, 0.1)
    print(f"Result: {result}")
    print(f"Expected: (0.45, 0.1)")