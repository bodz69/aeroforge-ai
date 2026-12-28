from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.demand import demand
from aeroforge.core.fc.hover import hover_force
from aeroforge.core.fc.thrust import thrust_setpoint
from aeroforge.core.fc.steer import steer
from aeroforge.core.vehicle import GRAVITY

Vec = tuple[float, float, float]
Quat = tuple[float, float, float, float]

def outer(s: Memory, target: Vec, acceleration: Vec, mass: float, dt: float) -> tuple[Quat, float]:
    if s.cruise_mps is not None:
        north, east = steer(s, (target[0], target[1]), acceleration, dt)
    else:
        north = demand(s, 0, target[0], acceleration[0], dt)
        east = demand(s, 1, target[1], acceleration[1], dt)
    down = demand(s, 2, target[2], acceleration[2], dt)
    return thrust_setpoint(hover_force((north, east, down), mass, GRAVITY))
