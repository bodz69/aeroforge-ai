#!/usr/bin/env python3
from aeroforge.core.sim6.sensors import Reading
from aeroforge.core.fc.frame import frame
from aeroforge.core.fc.triple import triple

Vec = tuple[float, float, float]


def measurements(sensors: list[Reading]) -> tuple[Vec, Vec, tuple[float, ...] | None, float | None]:
    result_dict = frame(sensors)
    g_val = triple(result_dict.get("gyro", ()))
    a_val = triple(result_dict.get("accel", ()))
    gps_val = result_dict.get("gps", None)
    baro_entry = result_dict.get("baro")
    if baro_entry is not None:
        baro_val = baro_entry[0]
    else:
        baro_val = None
    return (g_val, a_val, gps_val, baro_val)