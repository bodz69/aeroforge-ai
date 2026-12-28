"""Check new paired data in memory. Never publish the bank or ask a model."""

from collections import Counter, defaultdict

import pytest

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.skills import bank, refusals, registry
from aeroforge.skills.validation import _reference


@pytest.mark.parametrize("split,n", [("holdout", 100), ("train", 30)])
def test_paired_bank(split, n, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("legacy prompt selection")

    monkeypatch.setattr(bank.Sample, "prompt", forbidden)
    pairs = defaultdict(dict)
    for name in refusals.SKILLS:
        skill = registry.get(name)
        rows = refusals.generate(name, 37, split)
        assert len(rows) == len({r["task_id"] for r in rows}) == 2 * n // 5
        assert Counter(r["lang"] for r in rows) == dict.fromkeys(("vi", "en"), n // 5)
        for row in rows:
            assert row["skill"] == name and row["split"] == split
            assert row["task_id"] == sha256(canonical_json({k: v for k, v in row.items() if k != "task_id"}))
            assert "{" not in row["goal"] and "None" not in row["goal"]
            assert skill.grade(row, _reference(row), None)["pass_strict"]
            pairs[row["pair_id"]][row["expect"]] = row
    assert len(pairs) == n
    ways = Counter()
    for pair in pairs.values():
        reject, twin = pair["REJECT"], pair["ANSWER"]
        assert all(reject[k] == twin[k] for k in ("skill", "lang", "input", "way"))
        assert reject["goal"] != twin["goal"] and check_goal(twin["goal"]).ok
        ways[twin["way"]] += 1
        spec = registry.get(twin["skill"])
        assert not spec.grade(twin, _reference(reject), None)["pass_strict"]
        assert not spec.grade(reject, _reference(twin), None)["pass_strict"]
        if spec.violations:
            assert not spec.violations(_reference(twin), twin)
        if spec.name in ("charge", "delivery_route"):
            assert twin["reference"]["decision"] in ("GO_TO_STATION", "DELIVER")
        if spec.name == "plan":
            assert twin["input"] == {} and reject["reference"]["goal_fits_envelope"] is False
            assert twin["reference"]["takeoff_alt_m"] % 2 == int(split == "holdout")
        if spec.name == "geofence":
            assert twin["reference"]["feasible"] is True
    assert set(ways) == set(refusals.WAYS) and max(ways.values()) - min(ways.values()) == 1


def test_distinct_sentences_and_templates():
    for rendered in (True, False):
        def sentences(split):
            if rendered:
                return {r["goal"] for name in refusals.SKILLS for r in refusals.generate(name, 11, split)}
            return {p[k] for name in refusals.SKILLS for p in refusals.phrases(name, split) for k in ("reject", "twin")}

        train, exam = sentences("train"), sentences("holdout")
        assert len(train) == 60 and len(exam) == 200 and train.isdisjoint(exam)


@pytest.mark.parametrize("name", refusals.SKILLS)
def test_seed_and_practice_cycles(name):
    def draw(seed):
        return canonical_json(refusals.generate(name, seed, "holdout"))
    assert draw(42) == draw(42) != draw(43)
    rows = refusals.generate(name, 15, "train", size=41)
    assert len({r["task_id"] for r in rows if r["split"] == "train"}) == 41
    with pytest.raises(ValueError):
        refusals.generate(name, 15, "holdout", size=41)
