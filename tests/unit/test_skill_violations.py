import json
import re
from copy import deepcopy

import pytest

from aeroforge.skills import charge, delivery_route, geofence, preflight
from aeroforge.skills.registry import get


def numbers(value):
    return {float(n) for n in re.findall(r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?", json.dumps(value))}


def corrupt(name, answer, inputs):
    bad = deepcopy(answer)
    if name == "geofence":
        if bad["feasible"]:
            zone = inputs["zones"][0]
            bad["waypoints"][-1] = {k: zone[k] for k in ("north_m", "east_m")}
        else:
            bad["waypoints"] = [inputs["target"]]
    elif name == "preflight":
        bad["decision"] = "NO_GO" if bad["decision"] == "GO" else "GO"
        bad["est_energy_wh"] = 0
    elif name == "charge":
        bad["station_id"] = next(s["id"] for s in inputs["stations"] if s["id"] != bad["station_id"])
        bad["est_energy_wh"] = 42
    elif bad["stops"]:
        bad["stops"].pop(0)
        bad["est_energy_wh"] = 0
    else:
        bad["waypoints_per_leg"] = [[]]
    return bad


@pytest.mark.parametrize("name", ["geofence", "charge", "delivery_route", "preflight"])
def test_feedback_is_reference_blind_on_200_train_tasks(name):
    skill = get(name)
    tasks = skill.generate("train", 720613, 34)[:200]
    assert len(tasks) == 200
    for task in tasks:
        ref = task["reference"]
        answer = ref.get("solution", ref)
        assert skill.violations(answer, task) == []
        inputs = task["input"]
        bad = corrupt(name, answer, inputs)
        issues = skill.violations(bad, {"input": inputs})
        assert issues and issues == skill.violations(bad, task)
        assert all(msg.endswith(".") and "\n" not in msg for msg in issues)
        hidden = numbers(ref) - numbers(inputs) - numbers(bad) - {0, 1, 2, 3, 5, 6, 10, 30, 200, -200, 250, .01}
        assert not hidden.intersection(numbers(issues))


def test_geofence_all_legs_limits_and_miss():
    inputs = {"target": {"north_m": 60, "east_m": 0}, "takeoff_alt_m": 10, "cruise_speed_mps": 5,
              "zones": [{"north_m": 30, "east_m": 0, "radius_m": 10}]}
    output = {**inputs, "feasible": True, "waypoints": [inputs["target"]]}
    issues = geofence.violations(output, {"input": inputs})
    assert len(issues) == 2 and "automatic return" in issues[1]
    output.update(takeoff_alt_m=31, cruise_speed_mps=0, waypoints=[{"north_m": 201, "east_m": 200}])
    messages = " ".join(geofence.violations(output, {"input": inputs}))
    assert all(key in messages for key in ("takeoff_alt_m", "cruise_speed_mps", "north_m", "250", "target"))
    assert geofence.violations({**output, "waypoints": []}, {"input": inputs})


def test_preflight_never_corrects_verdict_or_positive_estimates():
    answer = {"decision": "GO", "reasons": [], "est_time_s": 1, "est_energy_wh": 1}
    assert preflight.violations(answer, {}) == []
    assert preflight.violations({**answer, "decision": "NO_GO"}, {})
    assert len(preflight.violations({**answer, "reasons": ["FAKE"], "est_time_s": -1}, {})) == 3


def test_charge_checks_selected_station_and_own_estimates_only(monkeypatch):
    row = next(r for r in charge.generate("train", 42, 1) if r["family"] == "unavailable")
    answer = row.pop("reference")
    monkeypatch.setattr(charge, "_options", lambda *_: pytest.fail("searched alternatives"))
    assert "unknown" in " ".join(charge.violations({**answer, "station_id": "unknown"}, row))
    station = next(s for s in row["input"]["stations"] if not s["available"])
    assert "unavailable" in " ".join(charge.violations({**answer, "station_id": station["id"]}, row))
    issues = charge.violations({**answer, "est_energy_wh": 0, "est_arrival_soc_pct": 0}, row)
    assert len(issues) == 2 and not numbers(issues)
    row["input"]["uav"]["soc_pct"] = row["input"]["uav"]["reserve_pct"]
    assert "usable energy" in " ".join(charge.violations(answer, row))


def test_delivery_return_clearance_reserve_before_recharge_and_gross_estimates(monkeypatch):
    row = next(r for r in delivery_route.generate("train", 42, 1) if r["family"] == "charge_stop")
    answer = row.pop("reference")
    monkeypatch.setattr(delivery_route, "_options", lambda *_: pytest.fail("searched alternatives"))
    issues = delivery_route.violations({**answer, "est_total_time_s": 0, "est_energy_wh": 0}, row)
    assert len(issues) == 2 and not numbers(issues)
    inputs = row["input"]
    inputs["uav"]["soc_pct"] = inputs["uav"]["reserve_pct"]
    inputs["zones"] = [{**inputs["depot"], "radius_m": 1}]
    messages = " ".join(delivery_route.violations(answer, row))
    assert "touchdown" in messages and "reserve" in messages
    assert f"Leg {len(answer['stops']) + 1} from" in messages
    for stop, word in [({"type": "DROP", "id": "?"}, "unknown"), (answer["stops"][0], "repeats")]:
        assert word in " ".join(delivery_route.violations({**answer, "stops": [*answer["stops"], stop]}, row))
    unavailable = next(s for s in inputs["stations"] if not s["available"])
    stops = [answer["stops"][0], {"type": "CHARGE", "id": unavailable["id"]}]
    assert "unavailable" in " ".join(delivery_route.violations({**answer, "stops": stops}, row))
