from aeroforge.core.fc.drag import measured_drag
from aeroforge.core.fc.leg_switch import switch
from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.shorten import shorten
from aeroforge.core.fc.track import track


def steer(s: Memory, end: tuple[float, float], accel: tuple[float, float, float], dt: float) -> tuple[float, float]:
    cruise = s.cruise_mps
    assert cruise is not None
    switch(s, end)
    want = track(s.leg_start, end, (s.p[0], s.p[1]), cruise) if s.initialized else (0.0, 0.0)
    now = measured_drag(s.q, accel)
    for i in (0, 1):
        s.drag[i] = s.drag[i] + (now[i] - s.drag[i]) * dt / 0.2
    return shorten((2.0 * (want[0] - s.v[0]) - s.drag[0], 2.0 * (want[1] - s.v[1]) - s.drag[1]), 8.0)
