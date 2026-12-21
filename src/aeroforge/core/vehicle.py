"""AVS v1 validation and ideal static performance at rated maximum RPM."""

import json
import math
from functools import cache
from pathlib import Path

from aeroforge.application.model_schema import validate as validate_schema
from aeroforge.core.params import Row, cell_voltages, verified_json

MOTORS = {"quad_x": 4, "hexa_x": 6, "octa_x": 8}
GRAVITY = 9.80665


@cache
def _schema() -> Row:
    return verified_json("AVS.v1.schema.json")


def validate(vehicle: object) -> None:
    validate_schema(vehicle, _schema())


def load(path: str | Path) -> Row:
    vehicle: Row = json.loads(Path(path).read_bytes())
    validate(vehicle)
    return vehicle


def derived(vehicle: Row) -> dict[str, float]:
    """Throttle is normalized rotor speed. Thrust is quadratic in throttle."""
    validate(vehicle)
    count = MOTORS[vehicle["frame"]]
    omega = vehicle["motor"]["max_rpm"] * math.tau / 60
    per_motor = vehicle["prop"]["k_thrust"] * omega**2
    weight = vehicle["mass_kg"] * GRAVITY
    battery = vehicle["battery"]
    volts = cell_voltages(battery["chemistry"])
    nominal = volts["nominal_v"] * battery["cells"]
    return {
        "max_thrust_per_motor_n": per_motor,
        "max_thrust_n": count * per_motor,
        "hover_thrust_per_motor_n": weight / count,
        "hover_throttle": math.sqrt(weight / (count * per_motor)),
        "thrust_to_weight": count * per_motor / weight,
        "nominal_voltage_v": nominal,
        "empty_voltage_v": volts["empty_v"] * battery["cells"],
        "energy_wh": nominal * battery["capacity_mah"] / 1000,
    }
