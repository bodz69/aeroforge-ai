import csv
import json
from io import StringIO

import pytest

from aeroforge.application.commander_rules import review_windows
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
    assert list(schema["properties"]["sheet"]["properties"]) == [*review.STEPS, "broken"]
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
        windows = review_windows(inp["vehicle_log.csv"], tail=False)
        assert json.loads(review.SKILL.user_message(row))["input"] == dict(windows=windows, **inp)
        assert "windows" not in inp
        sheet = answer["sheet"]
        for key in review.STEPS:
            if key == "commands":
                assert len(sheet[key]) == len(inp["commands.csv"].splitlines()) - 1
            else:
                assert [line.split()[0] for line in sheet[key]] == windows.split(", ")
            assert all("BROKEN" in line or line.endswith("ok") for line in sheet[key])
        assert sheet["commands"][1] == "0 SET_ZONES: at 0, known zones, ok"
        assert bool(sheet["broken"]) == (label != "NOMINAL")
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


def test_pairs_across_windows_and_label_priority():
    from scripts.work_sheets import log_review

    header = "t_s,link_age_s,sats,gps_error_m,battery_pct,rate_rms_dps,motor_0_pct,motor_1_pct,motor_2_pct,motor_3_pct\n"
    data = {"commands.csv": "t_s,command\n0,SET_ZONES\n0.1,START\n"}

    def solve(rates, glitch=0):
        data["vehicle_log.csv"] = header + "".join(
            f"{i},0.5,{0 if i == 1 else 12},{glitch if i == 12 else 0},80,"
            f"{rates.get(i, 60)},{70 if i in (10, 11) else 67},60,60,60\n"
            for i in range(1, 13)
        )
        return log_review(data)

    weak = solve({10: 61})
    assert weak["label"] == "WEAK_MOTOR" and weak["time_s"] == 10
    assert all("BROKEN" in line for line in weak["sheet"]["motors"])
    tuning = solve({10: 61, 11: 61})
    assert tuning["label"] == "BAD_TUNING" and tuning["time_s"] == 0.1
    glitch = solve({10: 61, 11: 61}, 11)
    assert glitch["label"] == "GPS_GLITCH" and glitch["time_s"] == 12
    assert glitch["sheet"]["broken"] == [
        "BAD_TUNING high from second 10, caused since START 0.1",
        "WEAK_MOTOR from second 10",
        "GPS_GLITCH from second 12",
    ]


def test_motor_groups_keep_simultaneous_values_and_first_pair():
    from aeroforge.skills.telemetry import by_column
    from scripts.work_sheets import log_review

    csv_text = (
        "t_s,link_age_s,sats,gps_error_m,battery_pct,rate_rms_dps,motor_0_pct,motor_1_pct,motor_2_pct,motor_3_pct\n"
        "1,0,0,0,80,0,65,65,65,65\n"
        "2,0,12,0,80,0,65,65,74,65\n"
        "3,0,12,0,80,0,65,65,74,65\n"
        "4,0,12,0,80,0,66,66,75,66\n"
        "5,0,12,0,80,0,70,66,75,66\n"
        "5.2,0,12,0,80,0,70,66,75,66\n"
    )
    view = by_column("vehicle_log", csv_text)
    assert "motors_pct[0,1,2,3]: 1:65,65,65,65 2-3:65,65,74,65 4:66,66,75,66 5:70,66,75,66 5.2:70,66,75,66" in view
    answer = log_review({"vehicle_log.csv": csv_text, "commands.csv": "t_s,command\n0.1,START\n"})
    line, = answer["sheet"]["motors"]
    assert "1:65-65=0 2-3:74-65=9 4:75-66=9 5:75-66=9 5.2:75-66=9" in line
    assert answer["sheet"]["broken"] == ["WEAK_MOTOR from second 2"]
    assert answer["time_s"] == 2
