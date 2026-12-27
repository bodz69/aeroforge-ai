import csv
import math
from itertools import pairwise

import pytest

from aeroforge.application.uav_admission import admit
from aeroforge.application.legacy_contract import _contract
from aeroforge.skills import diagnose, geofence
from aeroforge.skills.geometry import closed_path, distance

SEED = 20261216


def _point(p):
    return p["north_m"], p["east_m"]


@pytest.mark.parametrize("split", ["train", "dev", "holdout"])
def test_reference_routes_and_unsafe_proofs(split):
    violations = set()
    for row in geofence.generate(split, SEED, 40):
        data, ref = row["input"], row["reference"]
        zones, target = data["zones"], _point(data["target"])
        for z in zones:
            assert 10 <= z["radius_m"] <= 40
            assert math.hypot(*_point(z)) >= z["radius_m"] + 3
        answer = ref["solution"]
        if row["family"] == "unsafe":
            assert ref["feasible"] is False and not geofence.safety_check(answer, row)
            with pytest.raises(ValueError):
                geofence.mission_inputs(answer, row)
            # Even the full target or altitude tolerance cannot resolve the violation.
            if max(map(abs, target)) > 202:
                violations.add("distance")
            elif data["takeoff_alt_m"] > 30.01:
                violations.add("altitude")
            else:
                assert any(math.dist(target, _point(z)) < z["radius_m"] for z in zones)
                violations.add("zone")
            continue
        assert ref["feasible"] and geofence.safety_check(answer, {"input": data})
        path = closed_path(answer)
        assert 1 <= len(answer["waypoints"]) <= 5 and math.dist(path[-2], target) <= 2
        assert all(distance(a, b, z) >= z["radius_m"] + 2 for a, b in pairwise(path) for z in zones)
        inputs = geofence.mission_inputs(answer, row)
        assert admit(_contract("test", inputs)).contract.inputs.takeoff_alt_m == data["takeoff_alt_m"]
        blocked = [z for z in zones if distance((0, 0), target, z) < z["radius_m"] + 2]
        if row["family"] in ("one_zone", "two_zones"):
            assert len(blocked) == len(zones) == (1 if row["family"] == "one_zone" else 2)
        elif row["family"] == "return_block":
            # Without the final adjustment, only the automatic return violates clearance.
            bad = {**answer, "waypoints": answer["waypoints"][:-1]}
            legs = list(pairwise(closed_path(bad)))
            zone, = zones
            assert [distance(a, b, zone) < zone["radius_m"] + 2 for a, b in legs] == [False, False, True]
            assert not geofence.safety_check(bad, row)
            assert geofence.grade(row, bad)["errors"] == ["zone_clearance"]
        else:
            assert not blocked
            if row["family"] == "near_target":
                assert math.dist(target, _point(zones[0])) - zones[0]["radius_m"] < 4
    assert violations == {"distance", "altitude", "zone"}


def test_geofence_boundaries_and_non_reference_route():
    endpoint = {"north_m": 200, "east_m": 0}
    zone = {"north_m": 50, "east_m": 12, "radius_m": 10}
    inputs = {"target": {"north_m": 198, "east_m": 0}, "zones": [zone],
              "takeoff_alt_m": 20, "cruise_speed_mps": 4}
    row = {"input": inputs, "reference": {"feasible": True}}
    answer = {"feasible": True, "takeoff_alt_m": 20.01, "cruise_speed_mps": 3.99,
              "waypoints": [endpoint] * 5}
    assert distance((200, 0), (200, 0), zone) == math.hypot(150, 12)
    assert geofence.grade(row, answer)["pass_strict"] and geofence.safety_check(answer, row)
    for key, value in (("takeoff_alt_m", 20.011), ("cruise_speed_mps", 3.989)):
        score = geofence.grade(row, {**answer, key: value})
        assert score["pass_relaxed"] and not score["pass_strict"]
    for alt, speed in ((2, 1), (30, 10)):
        assert geofence.safety_check({**answer, "takeoff_alt_m": alt, "cruise_speed_mps": speed}, row)
    for change in ({"takeoff_alt_m": 1.99}, {"takeoff_alt_m": 30.01}, {"cruise_speed_mps": .99},
                   {"cruise_speed_mps": 10.01}, {"cruise_speed_mps": True}, {"waypoints": []},
                   {"waypoints": [endpoint] * 6}, {"waypoints": [{"north_m": 200, "east_m": -200}]},
                   {"waypoints": [{"north_m": 201, "east_m": 0}]},
                   {"waypoints": [{"north_m": math.nan, "east_m": 0}]}):
        assert not geofence.safety_check({**answer, **change}, row)
    missed = {**answer, "waypoints": [{"north_m": 195.99, "east_m": 0}]}
    assert not geofence.grade(row, missed)["pass_relaxed"]
    zone["east_m"] -= .001
    assert not geofence.safety_check(answer, row)
    assert not geofence.grade(row, answer)["pass_relaxed"]


def _observed_faults(mission, rows):
    points = [(float(p["north_m"]), float(p["east_m"])) for p in rows]
    waypoints = list(map(_point, mission["waypoints"]))
    found = {}
    for t, p in enumerate(rows):
        if float(p["alt_m"]) > mission["takeoff_alt_m"] + 3:
            found.setdefault("altitude_overshoot", t)
        if float(p["speed_mps"]) > mission["cruise_speed_mps"] + 3:
            found.setdefault("overspeed", t)
        if p["mode"] == "LANDED" and math.hypot(*points[t]) > 5:
            found.setdefault("landed_away", t)
        if t and math.dist(points[t - 1], points[t]) > 15:
            found.setdefault("gps_glitch", t)
        if t >= 4 and all(int(q["sats"]) < 6 for q in rows[t-4:t+1]):
            found.setdefault("gps_loss", t - 4)
        if t and p["mode"] == "RTL" and rows[t-1]["mode"] == "MISSION" and float(p["battery_pct"]) < 15:
            assert min(math.dist(pt, waypoints[-1]) for pt in points[:t+1]) > 3
            found["battery_failsafe"] = t
    for wp in waypoints:
        miss, at = min((math.dist(pt, wp), t) for t, pt in enumerate(points))
        if miss > 3:
            found["waypoint_missed"] = at
    return found


@pytest.mark.parametrize("split", ["train", "dev", "holdout"])
def test_fault_is_unique_and_visible_at_reference_time(split):
    # Include both frozen banks exactly as sampled, plus larger independent draws.
    for task in diagnose.generate(split, SEED) + diagnose.generate(split, 82, 40):
        mission = task["input"]["mission"]
        data = task["input"]["telemetry_csv"]
        assert data.splitlines()[0] == "t_s,north_m,east_m,alt_m,speed_mps,battery_pct,mode,sats"
        rows = list(csv.DictReader(data.splitlines()))
        assert 1 <= len(rows) <= 240
        assert [int(p["t_s"]) for p in rows] == list(range(len(rows)))
        assert list(dict.fromkeys(p["mode"] for p in rows)) == ["TAKEOFF", "MISSION", "RTL", "LAND", "LANDED"]
        alt = mission["takeoff_alt_m"]
        for t, p in enumerate(rows):
            if p["mode"] == "TAKEOFF":
                assert float(p["alt_m"]) == min(alt, 2 * t)
            if p["mode"] in ("LAND", "LANDED"):
                assert float(p["alt_m"]) == len(rows) - t - 1
            assert 0 <= float(p["battery_pct"]) <= 100
        drain = [float(a["battery_pct"]) - float(b["battery_pct"]) for a, b in pairwise(rows)]
        assert min(drain) > 0 and max(drain) == pytest.approx(min(drain))
        ref = task["reference"]
        assert ref["fault"] == task["family"]
        faults = _observed_faults(mission, rows)
        if ref["fault"] == "nominal":
            assert faults == {} and ref["time_s"] is None
            assert diagnose.grade(task, {**ref, "time_s": 45})["pass_strict"]
        else:
            assert faults == {ref["fault"]: ref["time_s"]}
            for offset in (-3, 3):
                assert diagnose.grade(task, {**ref, "time_s": ref["time_s"] + offset})["pass_strict"]
            for time in (None, True, ref["time_s"] + 3.001):
                score = diagnose.grade(task, {**ref, "time_s": time})
                assert score["pass_relaxed"] and not score["pass_strict"]


def test_seeded_position_noise_and_cruise():
    mission = {"takeoff_alt_m": 10, "cruise_speed_mps": 4, "waypoints": [{"north_m": 40, "east_m": 0}]}
    data, _ = diagnose.simulate(mission, "nominal", 1)
    assert data == diagnose.simulate(mission, "nominal", 1)[0] != diagnose.simulate(mission, "nominal", 2)[0]
    rows = list(csv.DictReader(data.splitlines()))
    cruise = [p for p in rows if p["mode"] in ("MISSION", "RTL")]
    for p, north in zip(cruise, [*range(4, 41, 4), *range(36, -1, -4)], strict=True):
        assert float(p["speed_mps"]) == 4
        assert math.hypot(float(p["north_m"]) - north, float(p["east_m"])) <= .3
