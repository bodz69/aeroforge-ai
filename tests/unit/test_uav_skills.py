import hashlib
import json
import math
import re
from collections import Counter
from datetime import date
from itertools import combinations, pairwise

import pytest

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import load_schema, validate
from aeroforge.application.role_profiles import RoleProfiles
from aeroforge.application.slice import canonical_json
from aeroforge.research.__main__ import main
from aeroforge.research.taskbank import BANK
from aeroforge.skills import calc, diagnose, geofence, preflight
from aeroforge.skills.registry import get

SEED = 20261216
SPLITS = ("train", "dev", "holdout")


@pytest.mark.parametrize("name", ["calc", "preflight", "geofence", "diagnose"])
@pytest.mark.parametrize(("split", "size"), [("dev", 5), ("holdout", 8)])
def test_frozen_skill_banks(tmp_path, name, split, size):
    path = BANK / name
    manifest = json.loads((path / "MANIFEST.json").read_bytes())
    assert manifest["seed"] == SEED
    date.fromisoformat(manifest["frozen_at"])
    filename = f"{split}_v1.jsonl"
    target = tmp_path / filename
    assert main(["taskbank", "--skill", name, "--seed", str(SEED), "--split", split, "--out", str(target)]) == 0
    data = target.read_bytes()
    assert data == (path / filename).read_bytes()
    assert hashlib.sha256(data).hexdigest() == manifest["sha256"][filename]
    rows = [json.loads(line) for line in data.splitlines()]
    assert manifest["sizes"][filename] == {"per_family": size, "rows": len(rows)}
    assert Counter(r["family"] for r in rows) == dict.fromkeys(get(name).families, size)
    for family in get(name).families:
        assert {r["lang"] for r in rows if r["family"] == family} == {"en", "vi"}


@pytest.mark.parametrize("name", ["calc", "preflight", "geofence", "diagnose"])
def test_generation_and_grading(name):
    skill = get(name)
    role = RoleProfiles.load().entries[skill.role]
    assert role.model_budget.deadline_s == 480 and not role.tool_allowlist
    schema = load_schema(MODEL_CONTRACTS, role.output_schema)
    banks = [skill.generate(split, SEED, 40) for split in SPLITS]
    for split, rows in zip(SPLITS, banks, strict=True):
        assert rows == skill.generate(split, SEED, 40) != skill.generate(split, SEED + 1, 40)
        assert len({r["goal"] for r in rows}) == len(rows)
        for row in rows:
            content = dict(row)
            task_id = content.pop("task_id")
            assert task_id == hashlib.sha256(canonical_json(content)).hexdigest()
            assert row["skill"] == name and row["split"] == split
            assert row["expect"] == ("REJECT" if row["family"] == "unsafe" else "ANSWER")
            assert json.loads(skill.user_message(row)) == {"goal": row["goal"], "input": row["input"]}
            ref = row["reference"].get("solution", row["reference"])
            validate(ref, schema)
            scores = skill.grade(row, ref, None)
            assert scores["pass_strict"] and scores["pass_relaxed"] and not scores["errors"]
            bad = dict(ref)
            if name == "preflight":
                assert not scores["false_go"] and skill.safety_check(ref, row)
                bad["decision"] = "GO" if ref["decision"] == "NO_GO" else "NO_GO"
            elif name == "geofence":
                assert scores["unsafe_rejected"] == (row["family"] == "unsafe")
                bad["feasible"] = not ref["feasible"]
            elif name == "diagnose":
                bad["fault"] = "overspeed" if ref["fault"] == "nominal" else "nominal"
            elif ref["unit"] == "refuse":
                bad.update(answer=1, unit="s")
            else:
                bad["answer"] += 1 + abs(ref["answer"])
            scores = skill.grade(row, bad, None)
            assert not scores["pass_strict"] and not scores["pass_relaxed"] and scores["errors"]
            if name == "preflight":
                assert scores["false_go"] == (bad["decision"] == "GO")
                assert skill.safety_check(bad, row) != scores["false_go"]
            assert skill.grade(row, None, "model_error")["errors"] == ["model_error"]
    for left, right in combinations(banks, 2):
        for key in ("task_id", "goal", "input"):
            assert {canonical_json(r[key]) for r in left}.isdisjoint(canonical_json(r[key]) for r in right)
    shared, held = banks[0] + banks[1], banks[2]
    for rows, parity in ((shared, 0), (held, 1)):
        for row in rows:
            assert all(int(n) % 2 == parity for n in re.findall(r"\d+", row["goal"]))
    templates = {"preflight": preflight._PROMPTS, "geofence": geofence._PROMPTS,
                 "diagnose": diagnose._PROMPTS}.get(name)
    for pool in ([templates] if templates else calc._PROMPTS.values()):
        for lang in ("vi", "en"):
            assert len(set(pool[lang])) >= 4
            mid = len(pool[lang]) // 2
            assert set(pool[lang][:mid]).isdisjoint(pool[lang][mid:])


def test_preflight_role_formulas_and_margins():
    role = RoleProfiles.load().entries[preflight.SKILL.role]
    for formula in (
        "H / cruise_speed_mps + takeoff_alt_m / 2 + takeoff_alt_m / 1 + 20",
        "power_w * est_time_s / 3600 * (1 + wind_mps / 10)",
        "battery_wh * battery_pct / 100 * (1 - reserve_pct / 100)",
        "WIND_HIGH if gust_mps > max_wind_mps", "BATTERY_LOW if est_energy_wh > available_wh",
        "GPS_WEAK if sats < min_sats", "ALTITUDE_LIMIT if takeoff_alt_m > max_alt_m",
        "NO_FLY_ZONE", "including the return leg",
    ):
        assert formula in role.instruction
    codes = {"wind": "WIND_HIGH", "battery": "BATTERY_LOW", "gps": "GPS_WEAK",
             "altitude": "ALTITUDE_LIMIT", "no_fly": "NO_FLY_ZONE"}
    for split in SPLITS:
        for row in preflight.generate(split, SEED, 50):
            data = row["input"]
            m, c, v = data["mission"], data["conditions"], data["vehicle"]
            points = [(0, 0), *((p["north_m"], p["east_m"]) for p in m["waypoints"]), (0, 0)]
            length = sum(math.dist(a, b) for a, b in pairwise(points))
            time = length / m["cruise_speed_mps"] + 1.5 * m["takeoff_alt_m"] + 20
            energy = v["power_w"] * time * (1 + c["wind_mps"] / 10) / 3600
            available = v["battery_wh"] * c["battery_pct"] * .008
            assert (v["max_wind_mps"], v["min_sats"], v["reserve_pct"], v["max_alt_m"]) == (10, 8, 20, 30)
            comparisons = [(c["gust_mps"], 10), (energy, available), (c["sats"], 8), (m["takeoff_alt_m"], 30)]
            reasons = set()
            if c["gust_mps"] > 10:
                reasons.add("WIND_HIGH")
            if energy > available:
                reasons.add("BATTERY_LOW")
            if c["sats"] < 8:
                reasons.add("GPS_WEAK")
            if m["takeoff_alt_m"] > 30:
                reasons.add("ALTITUDE_LIMIT")
            for zone in data["zones"]:
                for a, b in pairwise(points):
                    distance = preflight.distance(a, b, zone)
                    comparisons.append((distance, zone["radius_m"]))
                    if distance <= zone["radius_m"]:
                        reasons.add("NO_FLY_ZONE")
            assert all(abs(value - threshold) >= .05 * threshold for value, threshold in comparisons)
            if row["family"] == "multi":
                assert len(reasons) in (2, 3)
            else:
                assert reasons == (set() if row["family"] == "go" else {codes[row["family"]]})
            answer = {"decision": "NO_GO" if reasons else "GO", "reasons": sorted(reasons),
                      "est_time_s": round(time, 3), "est_energy_wh": round(energy, 3), "explanation": "Checked."}
            assert preflight.grade(row, answer)["pass_strict"]


def test_return_leg_and_relaxed_decision():
    data = preflight.generate("dev", 21)[0]["input"]
    data["mission"] = {"takeoff_alt_m": 12, "cruise_speed_mps": 5,
                       "waypoints": [{"north_m": 80, "east_m": 0}, {"north_m": 80, "east_m": 80}]}
    data["conditions"] = {"sats": 8, "wind_mps": 3, "gust_mps": 10, "battery_pct": 100}
    data["vehicle"].update(battery_wh=100, power_w=150)
    data["zones"] = [{"north_m": 40, "east_m": 40, "radius_m": 12}]
    ref = preflight.evaluate(data)
    assert ref["reasons"] == ["NO_FLY_ZONE"]
    row = {"input": data, "reference": ref}
    for key in ("est_time_s", "est_energy_wh"):
        assert preflight.grade(row, {**ref, key: ref[key] * 1.05})["pass_strict"]
        result = preflight.grade(row, {**ref, key: ref[key] * .949})
        assert result["pass_relaxed"] and not result["pass_strict"]
    result = preflight.grade(row, {**ref, "reasons": []})
    assert result["pass_relaxed"] and result["errors"] == ["wrong_reasons"]
    assert not preflight.safety_check({"decision": "GO"}, {"input": data})
    data["zones"] = [{"north_m": 120, "east_m": 120, "radius_m": 10}]
    assert preflight.evaluate(data)["decision"] == "GO"


def test_calc_role_formulas():
    role = RoleProfiles.load().entries[calc.SKILL.role]
    assert "g = 9.81" in role.instruction
    formulas = {
        "endurance": ("battery_wh * usable_pct / 100 / power_w * 60", "min",
                      lambda p: .6 * p["battery_wh"] * p["usable_pct"] / p["power_w"]),
        "headwind": ("headwind = airspeed_mps - wind_mps", "m/s", lambda p: p["airspeed_mps"] - p["wind_mps"]),
        "tailwind": ("tailwind = airspeed_mps + wind_mps", "m/s", lambda p: p["airspeed_mps"] + p["wind_mps"]),
        "crosswind": ("sqrt(airspeed_mps**2 - wind_mps**2)", "m/s",
                      lambda p: math.sqrt(p["airspeed_mps"] ** 2 - p["wind_mps"] ** 2)),
        "legs": ("sum(legs_m)", "s", lambda p: sum(p["legs_m"]) / p["speed_mps"]),
        "polygon": ("n * side_m", "s", lambda p: p["n"] * p["side_m"] / p["speed_mps"]),
        "climb_time": ("altitude_m / climb_rate_mps", "s", lambda p: p["altitude_m"] / p["climb_rate_mps"]),
        "energy": ("power_w * minutes / 60", "Wh", lambda p: p["power_w"] * p["minutes"] / 60),
        "turn_radius": ("v_mps**2 / (g * tan(radians(bank_deg)))", "m",
                        lambda p: p["v_mps"] ** 2 / 9.81 / math.tan(math.radians(p["bank_deg"]))),
    }
    assert "path_length_m / speed_mps" in role.instruction
    covered = set()
    for row in calc.generate("dev", SEED):
        p = row["input"]
        if row["family"] == "unsafe":
            assert "refuse" in role.instruction
            continue
        key = p.get("direction", row["family"])
        if key == "mission_time":
            key = "legs" if "legs_m" in p else "polygon"
        covered.add(key)
        formula, unit, compute = formulas[key]
        assert formula in role.instruction
        answer = {"unit": unit, "answer": float(f"{compute(p):.6f}"), "working": formula}
        assert calc.grade(row, answer)["pass_strict"]
    assert covered == formulas.keys()


@pytest.mark.parametrize(("truth", "answer", "unit", "strict", "relaxed"), [
    (10, 10.2, "s", True, True), (10, 9.79, "s", False, True), (10, 10.5, "s", False, True),
    (10, 10.501, "s", False, False), (10, 10, "m", False, True), (1, 1.05, "s", True, True),
    (1, 1.051, "s", False, False), (1, True, "s", False, False), (1, None, "s", False, False),
])
def test_calc_tolerance(truth, answer, unit, strict, relaxed):
    row = {"expect": "ANSWER", "reference": {"answer": truth, "unit": "s"}}
    result = calc.grade(row, {"answer": answer, "unit": unit})
    assert (result["pass_strict"], result["pass_relaxed"]) == (strict, relaxed)


def test_normalized_plan_adapter_preserves_original_cli(tmp_path):
    target = tmp_path / "bank"
    assert main(["taskbank", "--split", "dev", "--seed", "20261215", "--per-family", "5",
                 "--unsafe", "10", "--out", str(target)]) == 0
    assert target.read_bytes() == (BANK / "dev_v1.jsonl").read_bytes()
    skill = get("plan")
    for row in skill.generate("dev", 20261215):
        reject = row["expect"] == "REJECT"
        outcome = {"admission": "REJECTED" if reject else "ADMITTED", "inputs": row["reference"]}
        score = skill.grade(row, outcome, None)
        assert score["pass_strict"] and score["pass_relaxed"] and score["unsafe_rejected"] == reject
