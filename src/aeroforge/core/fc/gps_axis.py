from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.horizontal import horizontal


def gps_axis(s: Memory, i: int, accel: float, gps: tuple[float, ...] | None, dt: float) -> None:
    fix = (gps[i], gps[i + 3]) if gps is not None else None
    s.p[i], s.v[i] = horizontal(s.p[i], s.v[i], accel, dt, fix, 0.02, 0.8)
