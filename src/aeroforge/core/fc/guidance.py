from aeroforge.core.fc.gate import Gate


def guidance(g: Gate, now: float, position: tuple[float, float, float],
              velocity: tuple[float, float, float], dt: float) -> tuple[float, float, float]:
    if g.hold is True and g.flight.mode == "HOLD" and g.action != "HOLD":
        return g.anchor
    if g.action == "HOLD" and g.flight.mode == "HOLD":
        elapsed = now - g.started
        if elapsed < g.params.get("FS_HOLD_S", 6.0):
            return g.anchor
        g.flight.mode = "LAND"
    target, edges = g.flight.step(position, velocity, dt)
    if g.flight.mode == "LAND" and (g.action == "HOLD" or g.action == "LAND"):
        return (g.anchor[0], g.anchor[1], 1.0)
    return target
