from aeroforge.core.fc.complementary import complementary
from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.rotation import rotate
from aeroforge.core.vehicle import GRAVITY


def inertial(
    s: Memory,
    gyro: tuple[float, float, float],
    accel: tuple[float, float, float],
    dt: float,
) -> tuple[float, float, float]:
    s.q = complementary(s.q, gyro, accel, dt, s.params['EST_ACCEL_WEIGHT'])
    b_accel = rotate(s.q, accel)
    return (b_accel[0], b_accel[1], GRAVITY + b_accel[2])
