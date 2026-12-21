import math
from typing import Any

from aeroforge.core.fc.mixer import allocate


def motors(
    vehicle: dict[str, Any], thrust: float, torques: tuple[float, float, float]
) -> list[float]:
    sq_speeds = allocate(vehicle, thrust, torques[0], torques[1], torques[2])
    cap = vehicle["motor"]["max_rpm"] * math.tau / 60.0
    return [math.sqrt(sq) / cap for sq in sq_speeds]
