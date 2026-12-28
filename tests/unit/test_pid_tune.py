from time import process_time

import pytest

from aeroforge.core_runner_bench import bench
from aeroforge.skills.pid_tune import generate, grade
from aeroforge.skills.registry import profile_for, role_for
from aeroforge.skills.telemetry import column_view
from aeroforge.skills.base import user_message
from scripts.pid_sheet import fill


def test_bench():
    t = process_time()
    run = bench("roll", 0.045, 1, 12, 4, 11)
    assert process_time() - t < 2
    assert bench("roll", 0.045, 1, 12, 4, 11) == run
    assert run != bench("roll", 0.045, 1, 12, 4, 22)
    assert 0 < run.calm <= 0.76 and 0 < run.settle <= 1
    assert run.ripple == max(run.samples[-400:]) - min(run.samples[-400:])
    assert bench("roll", 0.045, 1, 5, 6, 11).over > 10
    assert bench("pitch", 0.08, 1, 8, 1, 11).settle > 1
    assert bench("altitude", 0.08, 1, 4, 1.6, 11).settle <= 3


def test_practice():
    role = role_for("pid_tune")
    assert role.view == "columns" and role.model_budget.max_output_tokens == 8192
    assert profile_for("v3", "caller", "pid_tune") == "precise_qwen35"
    with pytest.raises(ValueError):
        role_for("pid_tune", answer_format="v1")
    for row in generate("train", 123, 1):
        d = row["input"]
        assert "measured:" in column_view(user_message(row))
        assert 20 <= len(d["step.csv"].splitlines()) - 1 <= 30
        answer = fill(d, row["expect"] == "REJECT")
        assert grade(row, answer)["pass_strict"]
        assert not grade(row, dict(answer, loop="bad"))["pass_strict"]
        fast, slow = d["gains"].values()
        assert not grade(row, dict(loop=d["axis"], fast=fast, slow=slow))["pass_strict"]
