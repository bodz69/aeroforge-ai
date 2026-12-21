"""Velocity feedback with measured inertial acceleration."""


def velocity_pid(
    target: float,
    measured: float,
    accel: float,
    integral: float,
    dt: float,
    kp: float,
    ki: float,
    kd: float,
    limit: float
) -> tuple[float, float]:
    """
    PID velocity feedback controller.

    Args:
        target: Target velocity (m/s).
        measured: Measured NED velocity estimate (m/s).
        accel: Inertial acceleration measurement (m/s^2).
        integral: Previous integral term (seconds*acceleration units).
        dt: Time step (seconds).
        kp: Proportional gain.
        ki: Integral gain.
        kd: Derivative gain.
        limit: Clamping limit for integral term (>= 0).

    Returns:
        tuple: (output_acceleration, new_integral) in m/s^2.
    """
    # Error: target - measured
    error = target - measured
    
    # Integral term: ki * error * dt
    integral_term = ki * error * dt
    
    # Accumulate into previous integral and clamp result to [-limit, limit]
    new_integral = integral + integral_term
    if limit >= 0:
        new_integral = max(-limit, min(limit, new_integral))
    
    # Derivative term: -kd * accel (signed derivative)
    derivative_term = -kd * accel
    
    # Proportional term
    proportional_term = kp * error
    
    # Output
    output = proportional_term + new_integral + derivative_term
    
    return (output, new_integral)
