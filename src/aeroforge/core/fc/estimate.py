from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.inertial import inertial
from aeroforge.core.fc.gps_axis import gps_axis
from aeroforge.core.fc.baro_update import baro_update
from aeroforge.core.fc.level import level
from aeroforge.core.fc.shorten import shorten


def estimate(
    s: Memory,
    gyro: tuple[float, float, float],
    accel: tuple[float, float, float],
    gps: tuple[float, ...] | None,
    baro: float | None,
    dt: float,
) -> tuple[float, float, float]:
    a = inertial(s, gyro, accel, dt)
    if gps is not None and s.initialized:
        residual = shorten((gps[3] - s.v[0] - a[0] * dt, gps[4] - s.v[1] - a[1] * dt), 0.2)
        s.q = level(s.q, residual, s.params["EST_GPS_TILT_WEIGHT"])
    for i in (0, 1):
        gps_axis(s, i, a[i], gps, dt)
    baro_update(s, a[2], baro, dt)
    return a
