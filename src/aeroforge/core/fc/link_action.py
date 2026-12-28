from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.link_permit import permit
from aeroforge.core.fc.go_home import go_home


def action(g: Gate, command: str, now: float, position: tuple[float, float, float]) -> str:
    result = permit(g, command)
    if result == "accepted":
        g.anchor = position
        g.started = now
        g.flight.timer = 0.0
        if command == "HOLD":
            g.hold = True
        else:
            g.hold = False
        if command == "LAND":
            g.action = "LAND"
        elif command == "RTL":
            command = go_home(g, position)
        g.flight.mode = command
        if command == "LAND":
            g.action = "LAND"
    return result
