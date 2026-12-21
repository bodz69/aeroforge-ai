import math

import pytest

from aeroforge.core import vehicle
from aeroforge.core.params import CONTRACTS

EXAMPLES = CONTRACTS / "vehicles"


@pytest.mark.parametrize("name,n", [("quad_x_2kg", 4), ("hexa_x_8kg", 6)])
def test_performance(name: str, n: int) -> None:
    spec = vehicle.load(EXAMPLES / f"{name}.json")
    result = vehicle.derived(spec)
    assert result == vehicle.derived(spec)
    max_force = (
        spec["prop"]["k_thrust"] * (spec["motor"]["max_rpm"] * math.pi / 30) ** 2
    )
    hover = spec["mass_kg"] * 9.80665 / n
    assert hover <= 0.6 * max_force
    assert result["hover_thrust_per_motor_n"] == pytest.approx(hover)
    assert result["max_thrust_per_motor_n"] == pytest.approx(max_force)
    assert result["max_thrust_n"] == pytest.approx(max_force * n)
    assert result["thrust_to_weight"] == pytest.approx(max_force / hover)
    assert result["hover_throttle"] ** 2 == pytest.approx(hover / max_force)
    assert result["nominal_voltage_v"] == pytest.approx(22.2)
    assert result["empty_voltage_v"] == 21
    assert result["energy_wh"] == pytest.approx(
        22.2 * spec["battery"]["capacity_mah"] / 1000
    )
    assert spec["prop"]["diameter_in"] * 0.0254 < 2 * spec["arm_length_m"] * math.sin(
        math.pi / n
    )
    assert spec["motor"]["max_rpm"] <= spec["motor"]["kv"] * result["nominal_voltage_v"]


def test_octa_lion() -> None:
    spec = vehicle.load(EXAMPLES / "quad_x_2kg.json")
    spec["frame"] = "octa_x"
    spec["battery"]["chemistry"] = "lion"
    result = vehicle.derived(spec)
    assert result["nominal_voltage_v"] == pytest.approx(21.6)
    assert result["empty_voltage_v"] == 18
    assert result["max_thrust_n"] == 8 * result["max_thrust_per_motor_n"]


@pytest.mark.parametrize(
    "key,value",
    [
        ("version", "2"),
        ("frame", "tri"),
        ("mass_kg", 0),
        ("mass_kg", True),
        ("mass_kg", float("nan")),
        ("extra", 1),
        ("id", ""),
    ],
)
def test_schema(key: str, value: object) -> None:
    spec = vehicle.load(EXAMPLES / "quad_x_2kg.json")
    with pytest.raises(ValueError):
        vehicle.validate(spec | {key: value})
    del spec["sensors"]["noise"]["gyro_radps"]
    with pytest.raises(ValueError):
        vehicle.validate(spec)
