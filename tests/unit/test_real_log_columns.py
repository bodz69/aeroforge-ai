"""Synthetic peaks only. Neither real logs nor a live model are required."""

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from aeroforge.domain.model import ModelTimeout
from scripts import real_log_columns as columns, real_log_review as original, real_logs as pilot


def flight(*breaches, size=3):
    windows = [[12 + 4*i, 15 + 4*i, 5, 10, 60, 60, 22, 1410] for i in range(size)]
    for i, label in breaches:
        windows[i][original.LABELS.index(label) + 2] += 1
    label = breaches[0][1] if breaches else "NO_FAULT"
    second = 13 + 4 * breaches[0][0] - 2 * (label == "GYROSCOPE") if breaches else None
    return dict(task_id="synthetic", goal="Review", split="train", input=windows, subset=True,
                reference=dict(label=label, time_s=second))


@pytest.mark.parametrize("label", original.LABELS[:-1])
def test_columns_same_detector_and_local_words(label):
    row = flight((1, label), (2, label))
    row["input"][0][2] = None
    row["input"][0][-1] = -1
    (_, answer, _), = pilot.detect([row], columns)
    assert original.grade(row, answer)["pass_strict"]
    assert len(answer["sheet"]["broken"]) == 1
    lines = answer["sheet"]["windows"]
    assert "12-15:- missing" in lines[0] and "12-15:-1 ok" in lines[-1]
    assert lines[original.LABELS.index(label)].count(" OVER") == 2
    request = pilot.request(row, "role", columns)
    assert request == pilot.request(dict(row, reference={}, split="dev", subset=False), "role", columns)
    message = request.messages[-1]["content"]
    assert "OVER" not in message and " ok" not in message and label not in message
    assert message.splitlines()[1].startswith("position 5 12-15:- ")


def test_order_uses_span_before_gyro_adjustment_and_handles_full_size():
    row = flight((0, "MOTOR"), (1, "GPS"), (1, "GYROSCOPE"), size=90)
    row["input"][1][:2] = [16, 16]
    row["input"][0][1] = 15
    (_, answer, _), = pilot.detect([row], columns)
    assert len(answer["sheet"]["windows"]) == 90
    assert [line.split()[0] for line in answer["sheet"]["broken"]] == ["MOTOR", "GPS", "GYROSCOPE"]
    row = flight((0, "ACCELEROMETER"), (0, "GYROSCOPE"))
    assert columns.solve(row["input"])["label"] == "ACCELEROMETER"


def test_role_includes_clean_late_and_out_of_order_examples():
    rows = [flight(), flight(size=7), flight((0, "GYROSCOPE"), (2, "GPS")),
            flight((2, "ACCELEROMETER")), *[flight((1, label)) for label in original.LABELS[:-1]]]
    role = columns.examples(rows, pilot.SCHEMA)
    assert role.count("\nExample ") == 8
    answers = [json.loads(line.removeprefix("Answer: ")) for line in role.splitlines() if line.startswith("Answer: ")]
    assert sum(a["label"] == "NO_FAULT" for a in answers) == 2
    assert any(a["time_s"] == 21 for a in answers)
    assert any(len(a["sheet"]["broken"]) == 2 and a["label"] == "GYROSCOPE" for a in answers)
    with pytest.raises(ValueError, match="train"):
        columns.examples([*rows, dict(rows[0], split="dev")], pilot.SCHEMA)


def test_self_check_flags_words_copies_order_and_conclusion():
    windows = flight((0, "GPS"), (1, "MOTOR"))["input"]
    answer = columns.solve(windows)
    for before, after in [("6 OVER", "6 ok"), ("5 ok", "5 OVER"), ("5 ok", "4 ok"), ("position 5", "position 4")]:
        changed = deepcopy(answer)
        changed["sheet"]["windows"][0] = changed["sheet"]["windows"][0].replace(before, after)
        assert columns.violations(changed, windows)
    for change in [dict(label="MOTOR"), dict(time_s=5), dict(evidence="other")]:
        assert columns.violations(answer | change, windows)
    answer["sheet"]["broken"].reverse()
    assert columns.violations(answer, windows)
    clean = flight()["input"]
    assert columns.violations(columns.solve(clean) | {"label": "GPS"}, clean)
    old = original.solve(clean)
    old["sheet"]["windows"][0] = old["sheet"]["windows"][0].replace("ok", "BROKEN GPS")
    assert any("words" in issue for issue in columns.original_violations(old))


@pytest.mark.parametrize("failure", [False, True])
def test_pilot_one_repair_checkpoint_and_separate_score(tmp_path, monkeypatch, capsys, failure):
    row = flight((1, "GPS"))
    answer = columns.solve(row["input"])
    wrong = answer | {"label": "MOTOR"}
    calls = []

    def fake(self, request, *, repair_invalid):
        assert not repair_invalid
        calls.append(request)
        if len(calls) == 1:
            return SimpleNamespace(parsed=wrong)
        if failure:
            raise ModelTimeout()
        return SimpleNamespace(parsed=answer)

    monkeypatch.setattr(pilot.Gateway, "call", fake)
    monkeypatch.setattr(columns, "solve", lambda _: pytest.fail("offline solver used"))
    monkeypatch.setattr(original, "solve", lambda _: pytest.fail("offline detector used"))
    for run in (True, True, False):
        repairs = {}
        observations = list(pilot.pilot([row], "role", tmp_path, run=run, sheet=columns, repairs=repairs))
        assert observations == [(row, wrong, None)]
        pilot.summarize(observations, columns, repairs)
        first, final = capsys.readouterr().out.split("AFTER REPAIR")
        assert "ALL 1 0 0" in first and "strict right 0, wrong 1" in first
        assert ("ALL 1 0 0" if failure else "ALL 1 1 1") in final
    assert [c.trace.attempt for c in calls] == [1, 2]
    assert calls[1].messages[-2]["role"] == "assistant" and "label" in calls[1].messages[-1]["content"]
    assert pilot.estimate(calls[1].messages) + original.MAX_OUTPUT < 32768
    assert (tmp_path / "synthetic.repair.json").exists()
    with pytest.raises(ValueError, match="changed"):
        list(pilot.pilot([row], "role", tmp_path))


def test_no_repair_for_consistent_answer_even_when_grade_is_wrong(tmp_path, monkeypatch, capsys):
    row = flight()
    row["reference"] = dict(label="GPS", time_s=13)
    answer = columns.solve(row["input"])
    calls = []

    def fake(self, request, *, repair_invalid):
        calls.append(request.trace.attempt)
        return SimpleNamespace(parsed=answer)

    monkeypatch.setattr(pilot.Gateway, "call", fake)
    repairs = {}
    observations = pilot.pilot([row], "role", tmp_path, run=True, sheet=columns, repairs=repairs)
    pilot.summarize(observations, columns, repairs)
    assert calls == [1] and not repairs
    assert capsys.readouterr().out.count("ALL 1 0 0") == 2


def test_oversize_repair_drops_previous_answer_or_stops_before_call():
    row = flight()
    original_request = pilot.request(row, "role", columns)
    repair = pilot.repair_request(original_request, {"evidence": "1" * 25000}, ["Check evidence."])
    assert [m["role"] for m in repair.messages] == ["system", "user", "user"]
    assert pilot.estimate(repair.messages) + original.MAX_OUTPUT < 32768
    with pytest.raises(pilot.BudgetExceeded):
        pilot.repair_request(original_request, {}, ["1" * 25000])
