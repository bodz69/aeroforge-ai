from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.hazards import hazards
from aeroforge.core.fc.respond import respond
from aeroforge.core.fc.override import EMERGENCY


def monitor(g: Gate, now: float, position: tuple[float, float, float], link: bool, pct: float, fix: bool, gps: tuple[float, float]) -> list[str]:
    if g.flight.mode not in EMERGENCY:
        return []
    bad_flags = hazards(link, pct, fix, gps, position, g.params["BAT_LOW_PCT"])
    return respond(g, now, position, bad_flags)