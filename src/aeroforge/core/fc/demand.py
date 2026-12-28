from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.position import position_p
from aeroforge.core.fc.velocity import velocity_pid


def demand(s: Memory, i: int, target: float, accel: float, dt: float) -> float:
    p = s.params
    if i == 2:
        limits = (p["NAV_CLIMB_MPS"], p["NAV_DESCENT_MPS"])
        gains = (p["POS_D_P"], p["VEL_D_P"], p["VEL_D_I"], p["VEL_D_D"])
    else:
        limits = (3.0, 3.0)
        gains = (0.55, 1.3, 0.25, 0.03)
    desired_speed = 0.0
    if s.initialized:
        desired_speed = position_p(target, s.p[i], gains[0], *limits)
    result = velocity_pid(desired_speed, s.v[i], accel, s.vi[i], dt, gains[1], gains[2], gains[3], 1.2)
    s.vi[i] = result[1]
    return result[0]

