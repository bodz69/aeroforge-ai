"""Independent §5.3 checks on a CSV flight log and the declared destination."""

import csv
import math
from io import StringIO
from itertools import pairwise

from aeroforge.research.taskbank import Row

_FIELDS = ("t_s", "north_m", "east_m", "alt_m", "soc_wh", "soc_pct", "mode", "ground_speed_mps")


def _parse(telemetry_csv: str) -> list[Row]:
    reader = csv.DictReader(StringIO(telemetry_csv), strict=True)
    if reader.fieldnames != list(_FIELDS):
        raise ValueError("Unexpected telemetry header")
    samples: list[Row] = []
    for row in reader:
        numbers = {k: float(row[k]) for k in _FIELDS if k != "mode"}
        if (None in row or not all(map(math.isfinite, numbers.values()))
                or row["mode"] not in ("CRUISE", "LAND", "LANDED", "DEPLETED")):
            raise ValueError("Invalid telemetry sample")
        samples.append({**numbers, "mode": row["mode"]})
    if not samples:
        raise ValueError("Empty telemetry")
    return samples


def verify(telemetry_csv: str, inputs: Row, station_id: str | None = None) -> Row:
    """Never infer the declared station from the observed touchdown."""
    try:
        samples = _parse(telemetry_csv)
    except (ValueError, TypeError, csv.Error):
        return {"verdict": "FAIL", "checks": [{"name": "telemetry", "ok": False, "value": "invalid CSV"}]}

    checks: list[Row] = []

    def check(name: str, ok: bool, value: object) -> None:
        checks.append({"name": name, "ok": ok, "value": value})

    gaps = [b["t_s"] - a["t_s"] for a, b in pairwise(samples)]
    check("time", all(0 < gap <= 1 for gap in gaps), max(gaps, default=0))
    last = samples[-1]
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
    check("reserve", minimum >= reserve, minimum)
    depleted = sum(p["mode"] == "DEPLETED" for p in samples)
    check("no_depletion", depleted == 0, depleted)
    return {"verdict": "PASS" if all(c["ok"] for c in checks) else "FAIL", "checks": checks}
