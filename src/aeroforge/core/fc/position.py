def position_p(
    target: float, measured: float, kp: float, negative_limit: float, positive_limit: float
) -> float:
    """
    Compute control velocity using proportional gain logic.

    1. Subtract estimated position in metres from target.
    2. Multiply by kp (inverse seconds).
    3. Return velocity limited below by minus negative_limit and above by positive_limit.
    """
    error = target - measured
    velocity = error * kp
    return max(-negative_limit, min(velocity, positive_limit))
