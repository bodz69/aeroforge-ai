from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.vertical import vertical

def baro_update(s: Memory, down_accel: float, baro: float | None, dt: float) -> None:
    if baro is not None and not s.initialized:
        s.p[2] = -baro
        s.initialized = True
    h, v = vertical(
        -s.p[2],
        -s.v[2],
        -down_accel,
        dt,
        baro,
        0.08,
        0.08
    )
    s.p[2] = -h
    s.v[2] = -v