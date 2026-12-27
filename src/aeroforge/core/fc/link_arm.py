from typing import Any
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.link_ready import ready


def arm(g: Gate, health: dict[str, Any], loaded: bool, started: bool) -> str:
    if not ready(loaded, started, g.flight.mode):
        return "LINK_MODE"
    result = g.arm(health)
    first = result[0]
    if first == "MODE_ARMED":
        return "accepted"
    return first
