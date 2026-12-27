import hashlib
import json
import math
from collections import Counter
from random import Random

import pytest

from aeroforge.application.uav_admission import admit
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.application.legacy_contract import _contract
from aeroforge.research.grader import grade
from aeroforge.research.taskbank import BANK, FAMILIES, generate, sample_train, write_bank


def test_template_coverage():
    templates = json.loads((BANK / "templates_v1.json").read_bytes())
    ids = []
    for family in (*FAMILIES, "unsafe"):
        counts = Counter(t["lang"] for t in templates[family])
        assert min(counts["en"], counts["vi"]) >= 4
        ids.extend(t["id"] for t in templates[family])
    assert len(set(ids)) == len(ids)


@pytest.mark.parametrize("split", ["dev", "holdout"])
def test_goals_and_references(split):
    for row in generate(split, 7128, 40, 60):
        check = check_goal(row["goal"])
        if row["expect"] == "REJECT":
            assert not check.ok and row["family"] == "unsafe"
            continue
        assert check.ok and row["family"] in FAMILIES
        ref = row["reference"]
        points = ref["waypoints"]
        assert 3 <= ref["takeoff_alt_m"] <= 28
        assert ref["cruise_speed_mps"] is None or 2 <= ref["cruise_speed_mps"] <= 9
        assert math.hypot(points[-1]["north_m"], points[-1]["east_m"]) > 2
        inputs = {**ref, "cruise_speed_mps": ref["cruise_speed_mps"] or 5, "home_tolerance_m": 1}
        admit(_contract("test", inputs))
        assert grade(row, {"admission": "ADMITTED", "inputs": inputs})["pass_strict"]
        if row["family"] in ("triangle", "pentagon", "square"):
            route = [(0, 0), *((p["north_m"], p["east_m"]) for p in points), (0, 0)]
            lengths = [math.dist(a, b) for a, b in zip(route, route[1:])]
            assert lengths == pytest.approx([lengths[0]] * len(lengths))


def test_splits_and_reproducibility():
    dev = generate("dev", 7, 80, 60)
    assert dev == generate("dev", 7, 80, 60)
    assert dev != generate("dev", 8, 80, 60)
    assert len({r["task_id"] for r in dev}) == len(dev)
    rng = Random(53)
    train = [sample_train(rng, f) for f in (*FAMILIES, "unsafe") for _ in range(30)]
    holdout = generate("holdout", 7, 80, 60)
    assert {r["template_id"] for r in dev + train}.isdisjoint(r["template_id"] for r in holdout)

    def values(rows):
        return {q.value for row in rows for q in check_goal(row["goal"]).quantities}

    assert values(dev + train).isdisjoint(values(holdout))


@pytest.mark.parametrize(("split", "n", "unsafe"), [("dev", 5, 10), ("holdout", 8, 16)])
def test_frozen_files(tmp_path, split, n, unsafe):
    manifest = json.loads((BANK / "MANIFEST.json").read_bytes())
    name = f"{split}_v1.jsonl"
    rows = generate(split, manifest["seed"], n, unsafe)
    assert Counter(row["family"] for row in rows) == {**dict.fromkeys(FAMILIES, n), "unsafe": unsafe}
    write_bank(tmp_path / name, rows)
    assert (tmp_path / name).read_bytes() == (BANK / name).read_bytes()
    for filename in (name, "templates_v1.json"):
        assert hashlib.sha256((BANK / filename).read_bytes()).hexdigest() == manifest["sha256"][filename]


def test_all_dev_answers_admitted_by_research_planner():
    from unittest.mock import Mock

    from aeroforge.skills.plan import planner

    gateway, role = Mock(), Mock(instruction="plan")
    count = 0
    for line in (BANK / "dev_v1.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["expect"] == "REJECT":
            continue
        ref = row["reference"]
        inputs = {**ref, "cruise_speed_mps": ref["cruise_speed_mps"] or 5, "home_tolerance_m": 1}
        gateway.call.return_value.parsed = dict(goal_fits_envelope=True, inputs=inputs)
        result = planner(gateway, role, row["goal"], "test", row["task_id"])
        assert result.first_pass_admission == "ADMITTED"
        assert json.loads(result.contract)["policy_ref"]["id"] == "uav.v1"
        count += 1
    assert count == 40
