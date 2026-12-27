from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.link_permit import permit


def action(g: Gate, command: str, now: float, position: tuple[float, float, float]) -> str:
    result = permit(g, command)
    if result == "accepted":
        g.anchor = position
        g.started = now
        g.flight.timer = 0.0
        g.flight.mode = command
        g.action = command
    return result
