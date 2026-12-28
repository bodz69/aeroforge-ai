import csv
from io import StringIO

import pytest

from aeroforge.application.model_schema import load_schema, validate
from aeroforge.core_runner_bench import bench
from aeroforge.skills import log_review as review, registry


def test_bench_oscillation():
    for axis in ("roll", "pitch"):
        response = bench(axis, 0.045, 1, 12, review.GAIN, 11)
        assert response.over > 10 and response.settle > 1
        assert response.ripple > 0.5 and not response.unstable


def test_review_flights(monkeypatch):
    monkeypatch.syspath_prepend(str(registry.REPO_ROOT / "scripts"))
    from work_sheets import log_review

    role = registry.role_for("log_review")
    assert role.view == "columns" and role.model_budget.max_output_tokens == 8192
    for fmt in ("v1", "v2"):
        with pytest.raises(ValueError):
            registry.role_for("log_review", answer_format=fmt)
    schema = load_schema(registry.MODEL_CONTRACTS, role.output_schema)
    assert list(schema["properties"]["sheet"]["properties"]) == list(review.STEPS)
    from random import Random

    for label in review.FAMILIES:
        row = review.sample(review.bank.Sample(Random(1234), "train", label, "en", 0))
        inp = row["input"]
        lines = list(csv.DictReader(StringIO(inp["vehicle_log.csv"])))
        times = [float(r["t_s"]) for r in lines]
        assert len(times) <= 160
        assert all(0 < b - a <= 2 for a, b in zip([0, *times], times))
        assert ".0," not in inp["vehicle_log.csv"]
        answer = log_review(inp)
        validate(answer, schema)
        assert review.grade(row, answer)["pass_strict"]
        assert all(lines[-1].endswith("stop") for lines in answer["sheet"].values())
        wrong = dict(answer, time_s=1000)
        score = review.grade(row, wrong)
        assert score["pass_relaxed"] and not score["pass_strict"]
        assert review.grade(row, dict(label="NOMINAL"))["missed_fault"] == (
            label != "NOMINAL"
        )
        if label == "AIRSPACE_CHANGE":
            assert "HOLD" not in inp["commands.csv"]
        if label != "NOMINAL":
            t = row["reference"]["time_s"]
            assert review.grade(row, dict(answer, time_s=t + 3))["pass_strict"]
