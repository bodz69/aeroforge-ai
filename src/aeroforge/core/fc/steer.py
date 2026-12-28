from aeroforge.core.fc.drag import measured_drag
from aeroforge.core.fc.leg_switch import switch
from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.shorten import shorten
from aeroforge.core.fc.track import track


def steer(s: Memory, end: tuple[float, float], accel: tuple[float, float, float], dt: float) -> tuple[float, float]:
    cruise = s.cruise_mps
    assert cruise is not None
    p = s.params
    switch(s, end)
    want = track(s.leg_start, end, (s.p[0], s.p[1]), cruise, (p["POS_ALONG_P"], p["POS_SIDE_P"])) if s.initialized else (0.0, 0.0)
    now = measured_drag(s.q, accel)
    for i in (0, 1):
        s.drag[i] = s.drag[i] + (now[i] - s.drag[i]) * dt / p["NAV_DRAG_FILTER_S"]
    return shorten((p["VEL_H_P"] * (want[0] - s.v[0]) - s.drag[0], p["VEL_H_P"] * (want[1] - s.v[1]) - s.drag[1]), p["NAV_ACCEL_MPS2"])
