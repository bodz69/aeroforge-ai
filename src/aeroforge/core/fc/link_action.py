from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.link_permit import permit
from aeroforge.core.fc.go_home import go_home
from aeroforge.core.fc.stop_point import stop_point


def action(g: Gate, command: str, now: float, position: tuple[float, float, float], velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> str:
    result = permit(g, command)
    if result == "accepted":
        stop = stop_point(position, velocity, g.params.get("NAV_BRAKE_MPS2", 6.0))
        g.anchor = position if stop is None else stop
        g.started = now
        g.flight.timer = 0.0
        if command == "HOLD":
            g.hold = True
        else:
            g.hold = False
        if command == "LAND":
            g.action = "LAND"
        elif command == "RTL":
            command = go_home(g, position, stop)
        g.flight.mode = command
        if command == "LAND":
            g.action = "LAND"
    return result
