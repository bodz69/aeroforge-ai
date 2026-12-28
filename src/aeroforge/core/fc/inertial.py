from aeroforge.core.fc.complementary import complementary
from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.rotation import rotate
from aeroforge.core.vehicle import GRAVITY
import math


def inertial(
    s: Memory,
    gyro: tuple[float, float, float],
    accel: tuple[float, float, float],
    dt: float,
) -> tuple[float, float, float]:
    weight = s.params["EST_ACCEL_WEIGHT"]
    if abs(math.hypot(accel[0], accel[1], accel[2]) - GRAVITY) > s.params["EST_ACCEL_GATE_MPS2"]:
        weight = 0.0
    s.q = complementary(s.q, gyro, accel, dt, weight)
    b_accel = rotate(s.q, accel)
    return (b_accel[0], b_accel[1], GRAVITY + b_accel[2])
