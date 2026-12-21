from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.position import position_p
from aeroforge.core.fc.velocity import velocity_pid


def demand(s: Memory, i: int, target: float, accel: float, dt: float) -> float:
    desired_speed = 0.0
    if s.initialized:
        if i == 2:
            limits = (1.5, 1.0)
        else:
            limits = (3.0, 3.0)
        desired_speed = position_p(target, s.p[i], 0.55, *limits)
    result = velocity_pid(desired_speed, s.v[i], accel, s.vi[i], dt, 1.3, 0.25, 0.03, 1.2)
    s.vi[i] = result[1]
    return result[0]

