"""Render a single changed quantity and check its round trip on a private copy."""

import math
from copy import deepcopy

from aeroforge.research.taskbank import Row
from aeroforge.skills import charge, delivery_route, geofence, preflight, registry
from aeroforge.skills.validation import _reference
from aeroforge.twin.model import usable_energy


class Redraw(ValueError):
    """The sampler must try another physical task for this disturbance."""


def _margin(value: float, *limits: float) -> None:
    if any(abs(value - limit) <= .03 * abs(value) for limit in limits):
        raise Redraw("Conversion too close to a safety boundary")


def _convert(data: Row, key: str, factor: float, unit: str) -> str:
    # Never print scientific notation in a chat. Invert the actual printed digits.
    number = float(format(data[key] * factor, ".3g"))
    label = format(number, "f").rstrip("0").rstrip(".")
    data[key] = float(label) / factor
    return f"{label} {unit}"


def _pack(data: Row) -> str:
    # Wh alone doesn't specify pack voltage. Use an equivalent nominal 4S pack.
    return _convert(data, "battery_wh", 1000 / 14.8, "mAh") + " (14.8 V)"


def _math(p: Row, family: str, fields: Row) -> float:
    if family == "endurance":
        fields["pack"] = _pack(p)
        return float(p["battery_wh"] * p["usable_pct"] / 100 / p["power_w"] * 60)
    if family == "ground_speed":
        fields["speed"] = _convert(p, "airspeed_mps", 3.6, "km/h")
        v, w = p["airspeed_mps"], p["wind_mps"]
        if p["direction"] == "crosswind":
            return math.sqrt(v**2 - w**2)
        return float(v - w if p["direction"] == "headwind" else v + w)
    if family == "mission_time":
        if "legs_m" in p:
            legs = [{"length": x} for x in p["legs_m"]]
            fields["legs"] = ", ".join(_convert(leg, "length", .001, "km") for leg in legs)
            p["legs_m"] = [leg["length"] for leg in legs]
            length = sum(p["legs_m"])
        else:
            fields["side"] = _convert(p, "side_m", .001, "km")
            length = p["side_m"] * p["n"]
        return float(length / p["speed_mps"])
    if family == "climb_time":
        fields["alt"] = _convert(p, "altitude_m", 1 / .3048, "ft")
        return float(p["altitude_m"] / p["climb_rate_mps"])
    if family == "energy":
        fields["power"] = _convert(p, "power_w", .001, "kW")
        return float(p["power_w"] * p["minutes"] / 60)
    if family == "turn_radius":
        fields["speed"] = _convert(p, "v_mps", 3.6, "km/h")
        return float(p["v_mps"]**2 / (9.81 * math.tan(math.radians(p["bank_deg"]))))
    raise Redraw("An out-of-scope count has no flight units")


def converted(row: Row) -> Row:
    """Return only display slots. Never substitute the recomputed answer in the bank."""
    name, family = row["skill"], row["family"]
    shadow = deepcopy(row)
    p, ref = shadow["input"], shadow["reference"]
    refused = row["expect"] == "REJECT"
    fields: Row = {}
    if name == "calc":
        ref["answer"] = _math(p, family, fields)
    elif name == "plan":
        fields["alt"] = _convert(ref, "takeoff_alt_m", 1 / .3048, "ft")
        alt = ref["takeoff_alt_m"]
        _margin(alt, 2, 30)
        if (2 <= alt <= 30) != (2 <= row["reference"]["takeoff_alt_m"] <= 30):
            raise Redraw("Changed altitude decision")
    elif name == "preflight":
        mission = p["mission"]
        fields["alt"] = _convert(mission, "takeoff_alt_m", 1 / .3048, "ft")
        _margin(mission["takeoff_alt_m"], p["vehicle"]["max_alt_m"])
        _, energy, available = preflight.estimates(p)
        _margin(energy, available)
        shadow["reference"] = preflight.evaluate(p)
    elif name in ("geofence", "diagnose"):
        mission = p if name == "geofence" else p["mission"]
        fields["speed"] = _convert(mission, "cruise_speed_mps", 3.6, "km/h")
        speed = mission["cruise_speed_mps"]
        _margin(speed, 1, 10)
        if name == "geofence":
            solution = {**ref["solution"], "cruise_speed_mps": speed}
            if not refused and not geofence.safety_check(solution, shadow):
                raise Redraw("Changed route safety")
        else:
            # The observed CSV cannot be resimulated with a different target.
            # Require an exact inverse (apart from floating point representation).
            if not math.isclose(speed, row["input"]["mission"]["cruise_speed_mps"], abs_tol=1e-12, rel_tol=0):
                raise Redraw("Changed the planned speed in a recorded flight")
    elif name == "charge":
        fields["pack"] = _pack(p["uav"])
        available = usable_energy(p["uav"])
        for option in charge._options(p):
            _margin(available, option["est_energy_wh"])
        best = charge.oracle(p)
        if not refused:
            shadow["reference"] = best
    elif name == "delivery_route":
        fields["time"] = _convert(p, "charge_time_s", 1 / 60, "min")
        # Charging time adds no energy draw. It can change the fastest tour.
        best = delivery_route.oracle(p)
        if not refused:
            shadow["reference"] = best
    else:
        raise ValueError(name)
    if not registry.get(name).grade(shadow, _reference(row), None)["pass_strict"]:
        raise Redraw("Original answer fails on rounded task")
    return fields
