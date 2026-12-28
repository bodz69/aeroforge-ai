from typing import Any

from aeroforge.core.fc.reading import Reading
from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.measurements import measurements
from aeroforge.core.fc.estimate import estimate
from aeroforge.core.fc.outer import outer
from aeroforge.core.fc.inner import inner
from aeroforge.core.fc.motors import motors


class Controller:
    def __init__(self, vehicle: dict[str, Any], params: dict[str, Any] | None = None) -> None:
        self.vehicle = vehicle
        self.state = Memory()
        if params is not None:
            self.state.params = dict(params)
        inertia_dict = vehicle["inertia_kgm2"]
        self.moments = (inertia_dict["xx"], inertia_dict["yy"], inertia_dict["zz"])

    def step(self, sensors: list[Reading], setpoint: tuple[float, float, float], dt: float) -> list[float]:
        gyro, accel, gps, baro = measurements(sensors)
        acc = estimate(self.state, gyro, accel, gps, baro, dt)
        att, thrust = outer(self.state, setpoint, acc, self.vehicle["mass_kg"], dt)
        torqs = inner(self.state, att, gyro, self.moments, dt)
        return motors(self.vehicle, thrust, torqs)
