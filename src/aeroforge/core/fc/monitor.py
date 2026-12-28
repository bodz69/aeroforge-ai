from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.hazards import hazards
from aeroforge.core.fc.fence import breached
from aeroforge.core.fc.respond import respond
from aeroforge.core.fc.stop_point import stop_point
from aeroforge.core.fc.override import EMERGENCY


def monitor(g: Gate, now: float, position: tuple[float, float, float], link: bool, pct: float, fix: bool, gps: tuple[float, float], velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> list[str]:
    if g.flight.mode not in EMERGENCY:
        return []
    bad_flags = hazards(link, pct, fix, gps, position, g.params["BAT_LOW_PCT"], g.params.get("FS_NAV_ERROR_M", 10.0))
    bad_flags["FENCE"] = breached(g.params, position)
    stop = stop_point(position, velocity, g.params.get("NAV_BRAKE_MPS2", 6.0))
    return respond(g, now, position, bad_flags, stop)
