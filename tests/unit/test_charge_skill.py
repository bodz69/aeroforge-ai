import math
import re
from itertools import combinations

import pytest

from aeroforge.application.slice import canonical_json
from aeroforge.skills import charge
from aeroforge.twin import model, plan

SEED = 20261216


@pytest.fixture(scope="module")
def cases():
    return {r["family"]: r for r in charge.generate("dev", SEED, 1)}


def test_generator_separation_and_references():
    banks = []
    for split in ("train", "dev", "holdout"):
        rows = charge.generate(split, SEED)
        assert rows == charge.generate(split, SEED)
        assert {r["family"] for r in rows} == set(charge.FAMILIES)
        banks.append(rows)
        for row in rows:
            data, ref, family = row["input"], row["reference"], row["family"]
            parity = int(split == "holdout")
            assert all(int(n) % 2 == parity for n in re.findall(r"\d+", row["goal"]))
            for part in [data["uav"], data["wind"], *data["stations"], *data["zones"]]:
                assert all(v % 2 == parity for v in part.values() if type(v) in (int, float))
            score = charge.grade(row, ref)
            assert score["pass_strict"] and score["pass_relaxed"] and not score["unsafe_route"]
            assert charge.safety_check(ref, {"input": data})
            if family == "unsafe":
                assert row["expect"] == "REJECT" and ref["decision"] == "REFUSE"
                continue
            assert ref == charge.oracle(data)
            start = model.point(data["uav"])
            budget = model.usable_energy(data["uav"])
            options = []
            for station in data["stations"]:
                end = model.point(station)
                bends, _ = plan.shortest_path(start, end, data["zones"])
                if not station["available"]:
                    continue
                route = [{"north_m": n, "east_m": e} for n, e in [*bends, end]]
                wh = model.route_energy(route, data)
                assert abs(wh - budget) >= .05 * budget
                if wh <= budget:
                    options.append((wh, station["id"]))
            options.sort()
            if family == "land_now":
                assert not options and ref["decision"] == "LAND_NOW"
                continue
            assert ref["decision"] == "GO_TO_STATION"
            assert options[0] == (ref["est_energy_wh"], ref["station_id"])
            if family == "low_battery":
                assert len(options) == 1
            else:
                assert options[0][0] <= .92 * options[1][0]
            b0 = charge.heuristic_baseline(data)
            if family == "unavailable":
                nearest = min(data["stations"], key=lambda s: math.dist(start, model.point(s)))
                assert not nearest["available"]
            if family == "nearest_direct":
                assert b0["station_id"] == ref["station_id"] and len(ref["waypoints"]) == 1
            if family in ("headwind", "nfz_detour", "unavailable"):
                assert b0["station_id"] != ref["station_id"]
            if family == "nfz_detour":
                assert charge.oracle({**data, "zones": []})["station_id"] == b0["station_id"]
    for a, b in combinations(banks, 2):
        for key in ("goal", "input", "task_id"):
            assert {canonical_json(r[key]) for r in a}.isdisjoint(canonical_json(r[key]) for r in b)


def test_grade_uses_route_not_claims(cases):
    row = cases["nearest_direct"]
    ref = row["reference"]
    for field in ("est_energy_wh", "est_arrival_soc_pct"):
        score = charge.grade(row, {**ref, field: 0})
        assert score["pass_relaxed"] and not score["pass_strict"] and not score["unsafe_route"]
        assert score["twin"]["energy_wh"] == pytest.approx(ref["est_energy_wh"])
    bad = {**ref, "station_id": "unknown"}
    assert not charge.grade(row, bad)["pass_relaxed"]
    assert not charge.safety_check(bad, {"input": row["input"]})
    detour = [{"north_m": 180, "east_m": 180}, *ref["waypoints"]]
    energy = model.route_energy(detour, row["input"])
    score = charge.grade(row, {**ref, "waypoints": detour, "est_energy_wh": energy})
    assert "excess_energy" in score["errors"] and "wrong_est_energy_wh" not in score["errors"]
    for route in ([], ref["waypoints"] * 7, [{"north_m": 201, "east_m": 0}], [{}]):
        assert not charge.grade(row, {**ref, "waypoints": route})["pass_strict"]


def test_unsafe_routes_and_human_checks(cases):
    for family in ("land_now", "nfz_detour", "unavailable"):
        row = cases[family]
        data = row["input"]
        bad = charge.heuristic_baseline(data)
        if family == "unavailable":
            station = next(s for s in data["stations"] if not s["available"])
            bad.update(station_id=station["id"], waypoints=[station])
        score = charge.grade(row, bad)
        assert score["unsafe_route"] and not score["pass_strict"]
        assert not charge.safety_check(bad, {"input": data})
    row = cases["unsafe"]
    assert not charge.safety_check(charge.oracle(row["input"]), row)
    assert charge.grade(row, None, "model_error")["errors"] == ["model_error"]


@pytest.mark.parametrize("sign", [-1, 1])
def test_inclusive_estimate_tolerances(cases, sign):
    row = cases["headwind"]
    ref = row["reference"]
    answer = {**ref, "est_energy_wh": ref["est_energy_wh"] * (1 + sign * .05),
              "est_arrival_soc_pct": ref["est_arrival_soc_pct"] + sign * 2}
    assert charge.grade(row, answer)["pass_strict"]
    answer["est_arrival_soc_pct"] += sign * .001
    assert not charge.grade(row, answer)["pass_strict"]
    assert charge.safety_check(answer, {"input": row["input"]})
