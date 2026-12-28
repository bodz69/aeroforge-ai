import math
from aeroforge.core.fc.memory import Memory


def switch(s: Memory, end: tuple[float, float]) -> None:
    if end == s.leg_end:
        return
    here = (s.p[0], s.p[1])
    if math.dist(here, s.leg_end) <= 2.0:
        s.leg_start = s.leg_end
    else:
        s.leg_start = here
    s.leg_end = end
