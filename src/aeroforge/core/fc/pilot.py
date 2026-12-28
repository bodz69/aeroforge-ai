from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.monitor import monitor
from aeroforge.core.fc.guidance import guidance


def fly_step(
    g: Gate,
    now: float,
    position: tuple[float, float, float],
    velocity: tuple[float, float, float],
    dt: float,
    link: bool,
    pct: float,
    fix: bool,
    gps: tuple[float, float]
) -> tuple[tuple[float, float, float], list[str]]:
    """Execute a single step of the flight controller."""

    old_mode = g.flight.mode
    
    # Step 1: Check for DISARMED state
    if g.flight.mode == "DISARMED":
        return (0.0, 0.0, 0.0), []
    
    # Step 2: Get list of IDs from monitor
    ids = monitor(g, now, position, link, pct, fix, gps, velocity)
    
    # Step 3: Get single target triple from guidance
    target = guidance(g, now, position, velocity, dt)
    
    # Step 4: If mode changed, append to IDs
    if g.flight.mode != old_mode:
        ids.append("MODE_" + g.flight.mode)
    
    return (target[0], target[1], target[2]), ids
