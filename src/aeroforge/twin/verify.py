"""Independent §5.3 checks on a CSV flight log and the declared destination."""

import csv
import math
from io import StringIO
from itertools import pairwise

from aeroforge.research.taskbank import Row
from aeroforge.skills.geometry import distance
from aeroforge.twin.model import DELIVERY_LAG_S, point

_FIELDS = ("t_s", "north_m", "east_m", "alt_m", "soc_wh", "soc_pct", "mode", "ground_speed_mps")


def _parse(telemetry_csv: str, delivery: bool = False) -> list[Row]:
    reader = csv.DictReader(StringIO(telemetry_csv), strict=True)
    modes: tuple[str, ...] = ("CRUISE", "LAND", "LANDED", "DEPLETED")
    if delivery:
        modes += ("LAG", "DROP", "CHARGE", "CLIMB")
    fields = [*_FIELDS, "event"] if delivery else list(_FIELDS)
    if reader.fieldnames != fields:
        raise ValueError("Unexpected telemetry header")
    samples: list[Row] = []
    for row in reader:
        numbers = {k: float(row[k]) for k in _FIELDS if k != "mode"}
        if (None in row or not all(map(math.isfinite, numbers.values()))
                or row["mode"] not in modes or (delivery and row["event"] is None)):
            raise ValueError("Invalid telemetry sample")
        samples.append({**numbers, "mode": row["mode"], "event": row.get("event", "")})
    if not samples:
        raise ValueError("Empty telemetry")
    return samples


def verify(telemetry_csv: str, inputs: Row, station_id: str | None = None) -> Row:
    """Never infer the declared station from the observed touchdown."""
    delivery = "drops" in inputs
    try:
        samples = _parse(telemetry_csv, delivery)
    except (ValueError, TypeError, csv.Error):
        return {"verdict": "FAIL", "checks": [{"name": "telemetry", "ok": False, "value": "invalid CSV"}]}

    checks: list[Row] = []

    def check(name: str, ok: bool, value: object) -> None:
        checks.append({"name": name, "ok": ok, "value": value})

    gaps = [b["t_s"] - a["t_s"] for a, b in pairwise(samples)]
    check("time", all(0 < gap <= 1 for gap in gaps), max(gaps, default=0))
    last = samples[-1]
    if delivery:
        checks.extend(_delivery_checks(samples, inputs))
        clearance = min((distance(point(a), point(b), z) - z["radius_m"]
                         for a, b in pairwise(samples) for z in inputs["zones"]), default=None)
    else:
        target = station_id if station_id is not None else inputs.get("station_id")
        stations = [s for s in inputs["stations"] if s["id"] == target]
        station = stations[0] if len(stations) == 1 else None
        miss = (math.hypot(last["north_m"] - station["north_m"], last["east_m"] - station["east_m"])
                if station else None)
        check("landed", last["mode"] == "LANDED" and miss is not None and miss <= 2, miss)
        check("available", station is not None and station["available"] is True, target)
        clearance = min((math.hypot(p["north_m"] - z["north_m"], p["east_m"] - z["east_m"]) - z["radius_m"]
                         for p in samples for z in inputs["zones"]), default=None)
    check("zones", clearance is None or clearance > 0, clearance)
    uav = inputs["uav"]
    minimum = min(p["soc_wh"] for p in samples)
    reserve = uav["battery_wh"] * uav["reserve_pct"] / 100
    check("reserve", minimum >= reserve - (1e-10 if delivery else 0), minimum)
    depleted = sum(p["mode"] == "DEPLETED" for p in samples)
    check("no_depletion", depleted == 0, depleted)
    result: Row = {"verdict": "PASS" if all(c["ok"] for c in checks) else "FAIL", "checks": checks}
    if delivery:
        # Sum discharge intervals only. Subtracting final from initial would credit refills.
        result["total_time_s"] = last["t_s"] - samples[0]["t_s"]
        result["energy_wh"] = math.fsum(max(0., a["soc_wh"] - b["soc_wh"]) for a, b in pairwise(samples))
    return result


def _delivery_checks(samples: list[Row], inputs: Row) -> list[Row]:
    """Identify service from the log alone, without the planner's stop list or estimates."""
    depot, alt = point(inputs["depot"]), inputs["uav"]["alt_m"]
    last = samples[-1]
    miss = math.dist(point(last), depot)
    landed = last["mode"] == "LANDED" and last["alt_m"] == 0 and miss <= 2
    drops = {d["id"]: d for d in inputs["drops"]}
    stations = {s["id"]: s for s in inputs["stations"] if s["available"]}
    visited: list[str] = []
    charged: list[str] = []
    locations = available = timing = True
    start = samples[0]
    for i, sample in enumerate(samples):
        mode = sample["mode"]
        if i == 0 or samples[i - 1]["mode"] != mode or sample["event"]:
            start = sample
            if mode == "CHARGE" and not sample["event"]:
                available = False
            if mode == "DROP" and not sample["event"]:
                locations = False
        if sample["event"]:
            kind, _, key = sample["event"].partition(" ")
            if kind != mode or kind not in ("DROP", "CHARGE"):
                locations = False
            elif kind == "DROP":
                visited.append(key)
                locations &= key in drops and math.dist(point(sample), point(drops[key])) <= 2
            else:
                charged.append(key)
                available &= key in stations and math.dist(point(sample), point(stations[key])) <= 2
        if i == len(samples) - 1:
            break
        following = samples[i + 1]
        if mode != "CHARGE" and following["soc_wh"] > sample["soc_wh"] + 1e-10:
            timing = False
        if mode in ("LAG", "DROP", "CHARGE"):
            timing &= point(sample) == point(following) and sample["ground_speed_mps"] == 0
            timing &= sample["alt_m"] == (0 if mode == "CHARGE" else alt)
            if following["mode"] != mode or following["event"]:
                expected = {"LAG": DELIVERY_LAG_S, "DROP": inputs["drop_time_s"],
                            "CHARGE": inputs["charge_time_s"]}[mode]
                timing &= math.isclose(following["t_s"] - start["t_s"], expected, abs_tol=1e-9)
                if mode == "CHARGE":
                    timing &= math.isclose(following["soc_pct"], 100) and following["mode"] == "CLIMB"
        if mode == "CRUISE" and start is sample:
            timing &= i > 0 and samples[i - 1]["mode"] == "LAG"
    return [
        {"name": "landed", "ok": landed, "value": miss},
        {"name": "drops", "ok": locations and sorted(visited) == sorted(drops), "value": visited},
        {"name": "available", "ok": available, "value": charged},
        {"name": "service_and_lag", "ok": timing, "value": DELIVERY_LAG_S},
    ]
