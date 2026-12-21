from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.inertial import inertial
from aeroforge.core.fc.gps_axis import gps_axis
from aeroforge.core.fc.baro_update import baro_update


def estimate(
    s: Memory,
    gyro: tuple[float, float, float],
    accel: tuple[float, float, float],
    gps: tuple[float, ...] | None,
    baro: float | None,
    dt: float,
) -> tuple[float, float, float]:
    a = inertial(s, gyro, accel, dt)
    for i in (0, 1):
        gps_axis(s, i, a[i], gps, dt)
    baro_update(s, a[2], baro, dt)
    return a