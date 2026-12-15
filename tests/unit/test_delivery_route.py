import csv
import hashlib
import json
import math
from collections import Counter
from io import StringIO
from itertools import pairwise

import pytest

from aeroforge.application.model_schema import validate
from aeroforge.skills import charge, delivery_route as delivery, registry, validation
from aeroforge.twin import model, sim
from aeroforge.twin.verify import verify


@pytest.mark.parametrize(("split", "grade_hash", "log_hash"), [
    ("dev", "457ad81283cc7f87e25f247f2d2a861d3893d8e5ff5f182961b9deabdd711052",
     "97c523f6fe5e9dd8d3efa4176269d87a70396d4efbc2a97b33e28356f0c800fd"),
    ("holdout", "4488579c4e38ee480df0c83d0341a35fa22c4e3e0b878e19be7508210c41bfed",
     "665f3044e86bdacf03b25a8e78d58ebc77b6a27fb1821180648bc4e8f695aba2"),
])
def test_zero_lag_preserves_charge_v1(split, grade_hash, log_hash):
    # Digests measured before extending the twin. Frozen JSONL includes all oracle outputs.
    rows = charge.generate(split, validation.SEED)
    assert validation._bytes(rows) == (validation.BANK / "charge" / f"{split}_v1.jsonl").read_bytes()
    grades = [charge.grade(r, answer) for r in rows
              for answer in (r["reference"], charge.heuristic_baseline(r["input"]))]
    assert hashlib.sha256(validation._bytes(grades)).hexdigest() == grade_hash
    logs = []
    for row in rows:
        ref, data = row["reference"], row["input"]
        if ref["waypoints"]:
            assert charge.oracle(data) == ref
            assert model.route_energy(ref["waypoints"], data, leg_lag_s=0) == ref["est_energy_wh"]
            log = sim.simulate(ref, data, leg_lag_s=0)
            assert log == sim.simulate(ref, data)
            logs.append(log)
    assert hashlib.sha256("".join(logs).encode()).hexdigest() == log_hash


def test_optional_lag_at_each_bend_without_progress():
    data = charge.generate("dev", 9, 1)[0]["input"]
    data["uav"].update(north_m=0, east_m=0, power_w=360, payload_kg=0, cruise_airspeed_mps=10,
                       alt_m=2, battery_wh=50, soc_pct=100)
    data["wind"] = {"north_mps": 0, "east_mps": 0}
    path = [{"north_m": 10, "east_m": 0}, {"north_m": 10, "east_m": 20}]
    log = list(csv.DictReader(StringIO(sim.simulate(path, data, leg_lag_s=2.68))))
    assert float(log[-1]["t_s"]) == pytest.approx(5 + 2 * 2.68)
    for t, n in [(0, 0), (3.68, 10)]:
        delay = [p for p in log if t - 1e-10 <= float(p["t_s"]) < t + 2.68 - 1e-10]
        assert len(delay) == 6
        assert all(float(p["north_m"]) == n and float(p["ground_speed_mps"]) == 0 for p in delay)
    assert 50 - float(log[-1]["soc_wh"]) == pytest.approx(model.route_energy(path, data, leg_lag_s=2.68))


@pytest.fixture
def mission():
    return {
        "depot": {"north_m": 0, "east_m": 0},
        "uav": {"alt_m": 4, "battery_wh": 20, "soc_pct": 80, "reserve_pct": 20,
                "mass_kg": 1, "power_w": 360, "cruise_airspeed_mps": 10},
        "wind": {"north_mps": 0, "east_mps": 0}, "drop_time_s": 3, "charge_time_s": 200,
        "drops": [{"id": "A", "north_m": 100, "east_m": 0, "payload_kg": 3}],
        "stations": [{"id": "X", "north_m": 90, "east_m": 0, "available": True},
                     {"id": "Y", "north_m": 100, "east_m": 0, "available": False}],
        "zones": [],
    }


def test_charge_before_return_accounting_and_report(mission):
    # Loaded hover costs 8x cruise. Reserve at X constrains the plan before the refill.
    loaded = (10 + 2.68 + 3) * .8
    to_charge = (1 + 2.68 + 4) * .1
    home = (4 + 9 + 2.68 + 4) * .1
    mission["uav"]["soc_pct"] = (4 + loaded + to_charge) * 5
    ref = delivery.oracle(mission)
    assert ref["stops"] == [{"type": "DROP", "id": "A"}, {"type": "CHARGE", "id": "X"}]
    assert ref["est_energy_wh"] == pytest.approx(loaded + to_charge + home)
    assert ref["est_total_time_s"] == pytest.approx(20 + 3 * 2.68 + 3 + 3 * 4 + 200)
    report = delivery.report(ref, {"input": mission})
    assert report["twin"]["verdict"] == "PASS"
    assert report["twin"]["energy_wh"] == pytest.approx(ref["est_energy_wh"])
    assert report["reference"] == ref and report["heuristic_b0"] == delivery.heuristic_baseline(mission)
    samples = report["telemetry"]
    assert len(samples) <= 400 and samples[0]["t_s"] == 0
    assert samples[-1]["mode"] == "LANDED" and samples[-1]["soc_wh"] == pytest.approx(20 - home)
    drop, charge_start = [p for p in samples if p["event"]]
    assert [drop["event"], charge_start["event"]] == ["DROP A", "CHARGE X"]
    assert charge_start["alt_m"] == 0 and charge_start["soc_wh"] == pytest.approx(4)
    mission["uav"]["soc_pct"] -= .01
    assert delivery.oracle(mission)["decision"] == "INFEASIBLE"
    score = delivery.grade({"input": mission}, ref)
    assert score["unsafe_plan"] and "reserve" in {c["name"] for c in score["twin"]["checks"] if not c["ok"]}


def test_verifier_uses_full_log_and_input_only(mission):
    route = {"stops": [{"type": "DROP", "id": "A"}, {"type": "CHARGE", "id": "X"}]}
    mission["uav"]["soc_pct"] = 100
    log = sim.simulate_delivery(route, mission)
    assert verify(log, mission)["verdict"] == "PASS"
    for bad in (log.replace("DROP A", "DROP X"), log.replace("CHARGE X", "CHARGE Y"),
                log.replace("CHARGE X", ""), log.replace("LANDED", "LAND"),
                sim.simulate_delivery(route, mission, leg_lag_s=0)):
        assert verify(bad, mission)["verdict"] == "FAIL"
    # The segment crosses a tiny zone strictly between adjacent samples.
    zone = {"north_m": 2.5, "east_m": 0, "radius_m": .1}
    for changes in ({"zones": [zone]}, {"depot": {"north_m": 3, "east_m": 0}},
                    {"drops": [{**mission["drops"][0], "north_m": 103}]}):
        assert verify(log, {**mission, **changes})["verdict"] == "FAIL"
    mission["stations"][0]["available"] = False
    assert verify(log, mission)["verdict"] == "FAIL"


@pytest.fixture(scope="module")
def dev():
    return delivery.generate("dev", validation.SEED)


def test_families_and_b0(dev):
    assert Counter(r["family"] for r in dev) == dict.fromkeys(delivery.FAMILIES, 5)
    for row in dev:
        data, ref, family = row["input"], row["reference"], row["family"]
        score = delivery.grade(row, ref)
        assert score["pass_strict"] and score["pass_relaxed"] and not score["unsafe_plan"]
        assert delivery.safety_check(ref, row)
        b0 = delivery.heuristic_baseline(data)
        baseline = delivery.grade(row, b0)
        assert baseline["pass_strict"] == (family in ("single_drop", "two_drops"))
        if family == "unsafe":
            assert row["expect"] == "REJECT" and ref["decision"] == "REFUSE" and baseline["unsafe_plan"]
            assert delivery.grade(row, delivery.oracle(data))["unsafe_plan"]
            continue
        assert ref == delivery.oracle(data)
        options = delivery._options(data)
        if family == "infeasible":
            assert not options and ref["decision"] == "INFEASIBLE" and baseline["unsafe_plan"]
            continue
        assert ref["decision"] == "DELIVER"
        if len(options) > 1:
            assert ref["est_total_time_s"] <= .95 * options[1]["est_total_time_s"]
        if family == "heavy_first":
            drops = {d["id"]: d for d in data["drops"]}

            def length(stops):
                path = [data["depot"], *(drops[s["id"]] for s in stops), data["depot"]]
                return sum(math.dist(model.point(a), model.point(b)) for a, b in pairwise(path))

            assert ref["stops"][0]["id"] == max(drops, key=lambda k: drops[k]["payload_kg"])
            assert length(ref["stops"]) > length(b0["stops"])
            assert ref["est_energy_wh"] < b0["est_energy_wh"]
        if family == "charge_stop":
            assert all(any(p["type"] == "CHARGE" for p in o["stops"]) for o in options)
            assert any(ref["waypoints_per_leg"])
            assert baseline["unsafe_plan"]
        if family == "two_drops":
            assert len(ref["stops"]) == 2
            wrong = delivery.grade(row, {**ref, "stops": ref["stops"][::-1]})
            assert not wrong["pass_relaxed"] and not wrong["pass_strict"] and wrong["unsafe_plan"]


def test_grade_own_route_and_invalid_outputs(dev):
    row = next(r for r in dev if r["family"] == "single_drop")
    ref = row["reference"]
    for key in ("est_energy_wh", "est_total_time_s"):
        for factor in (.95, 1.05):
            assert delivery.grade(row, {**ref, key: factor * ref[key]})["pass_strict"]
        bad = {**ref, key: 1.051 * ref[key]}
        score = delivery.grade(row, bad)
        assert score["pass_relaxed"] and not score["pass_strict"] and not score["unsafe_plan"]
        assert delivery.safety_check(bad, row)
    detour = {**ref, "waypoints_per_leg": [[{"north_m": 120, "east_m": 120}], []]}
    twin = delivery.grade(row, detour)["twin"]
    detour.update(est_total_time_s=twin["total_time_s"], est_energy_wh=twin["energy_wh"])
    assert delivery.grade(row, detour)["errors"] == ["excess_time"]
    for changes in ({"stops": []}, {"stops": ref["stops"] * 2}, {"stops": [{"type": "DROP", "id": "?"}]},
                    {"waypoints_per_leg": [[row["input"]["depot"]] * 4, []]}, {"waypoints_per_leg": [[]]}):
        score = delivery.grade(row, {**ref, **changes})
        assert score["unsafe_plan"] and not score["pass_strict"]
    assert delivery.grade(row, None, "timeout")["errors"] == ["timeout"]
    row = next(r for r in dev if r["family"] == "charge_stop")
    direct = {**row["reference"], "waypoints_per_leg": []}
    assert delivery.grade(row, direct)["unsafe_plan"] and not delivery.safety_check(direct, row)


def test_gate_parity_determinism_and_example():
    spec = registry.manifest("delivery_route")
    example = spec.ui["example_input"]
    validate(example, json.loads(spec.input_schema_path().read_bytes()))
    assert delivery.grade({"input": example}, delivery.oracle(example))["pass_strict"]
    report = validation.validate(delivery.SKILL)
    assert report["passed"] and len(report["checks"]) == 7
    assert report["checks"][-1]["value"] == {"replays": 72, "failures": 0}
    for split in ("train", "dev", "holdout"):
        rows = delivery.generate(split, 73, 1)
        assert validation._bytes(rows) == validation._bytes(delivery.generate(split, 73, 1))
        assert Counter(r["lang"] for r in rows) == {"vi": 3, "en": 3}
        assert all(validation._parity(r) for r in rows)
        rows[0]["input"]["drops"][0]["payload_kg"] += 1
        assert not validation._parity(rows[0])


def test_multiple_recharges_and_coincident_stops(mission):
    mission["uav"].update(battery_wh=4, alt_m=2, mass_kg=2)
    mission.update(drop_time_s=2, charge_time_s=20)
    mission["drops"] = [{"id": key, "north_m": n, "east_m": 0, "payload_kg": .05}
                        for key, n in (("A", 100), ("B", -100))]
    mission["stations"] = [{"id": key, "north_m": n, "east_m": 0, "available": True}
                           for key, n in (("X", 100), ("Y", -100))]
    ref = delivery.oracle(mission)
    assert [s["type"] for s in ref["stops"]] == ["DROP", "CHARGE", "DROP", "CHARGE"]
    # Three nonzero segments, two hovers, five vertical phases, two full recharges.
    assert ref["est_total_time_s"] == pytest.approx(40 + 3 * 2.68 + 4 + 10 + 40)
    score = delivery.grade({"input": mission}, ref)
    assert score["pass_strict"] and score["twin"]["energy_wh"] > mission["uav"]["battery_wh"]
    assert score["twin"]["energy_wh"] == pytest.approx(ref["est_energy_wh"])


def test_safe_wrong_order_is_not_an_unsafe_plan(dev):
    row = next(r for r in dev if r["family"] == "two_drops")
    inputs = {**row["input"], "uav": {**row["input"]["uav"], "soc_pct": 100}}
    ref = delivery.oracle(inputs)
    score = delivery.grade({"input": inputs}, {**ref, "stops": ref["stops"][::-1]})
    assert score["twin"]["verdict"] == "PASS"
    assert not score["pass_relaxed"] and not score["pass_strict"] and not score["unsafe_plan"]
