"""Synthetic worksheets and local recordings only."""

import json
import sys
from types import SimpleNamespace

import pytest

from scripts import real_log_columns as columns, real_log_percent as percent, real_log_review as original
from scripts import real_log_score as scoring, real_logs as pilot
from tests.unit.test_real_log_columns import flight


def train():
    return [flight(), flight(size=7), flight((0, "GYROSCOPE"), (2, "GPS")),
            flight((2, "ACCELEROMETER")), *[flight((1, label)) for label in original.LABELS[:-1]]]


@pytest.mark.parametrize("sheet, expected", [
    (original, "ac442011f2c561a3bb5550ab2a0e2c3770b1bd8db133c0d00a72dd3ecdf0f66c"),
    (columns, "22f5ce8a7e817505dab54e8d25a1e15b4c9bf5e0884ea7103b6dcf3077dfb62c"),
])
def test_pre_mu20_bytes(sheet, expected):
    # Captured on abb2d79. Include the whole synthetic role, request messages and solver JSON.
    rows = train()
    role = sheet.examples(rows, pilot.SCHEMA)
    request = pilot.request(rows[2], role, sheet)
    assert pilot.digest([role, request.messages, sheet.solve(rows[2]["input"])]) == expected


def test_ceiling_copy_and_raw_conclusion():
    row = flight((1, "MOTOR"), (2, "GYROSCOPE"), size=4)
    windows = row["input"]
    windows[0][2] = None
    windows[2][-1] = 1688
    windows[3][-1] = -1
    message = percent.message(row)
    assert message.endswith("drive 1410 12-15:1410=100% 16-19:1411=101% 20-23:1688=120% 24-27:-1=0%")
    assert not set(message.split()).intersection(["OVER", "ok", "missing", *original.LABELS])
    assert message == percent.message(dict(row, reference={}, subset=False, split="dev"))
    (_, answer, _), = pilot.detect([row], percent)
    lines = answer["sheet"]["windows"]
    assert lines[0].startswith("position 5 12-15:- missing")
    assert lines[-1].endswith("1410=100% ok 16-19:1411=101% OVER 20-23:1688=120% OVER 24-27:-1=0% ok")
    assert answer["evidence"] == "drive 1411 over 1410 in 16-19, second 17"
    assert answer["sheet"]["broken"] == columns.solve(windows)["sheet"]["broken"]
    for _, limit, _ in original.CHECKS:
        for value in (limit - 1, limit, limit + 1, 10**20 + 1):
            share = percent.percent(value, limit)
            assert (share - 1) * limit < 100 * value <= share * limit
            assert (share >= 101) == (value > limit)


@pytest.mark.parametrize("before, after", [
    ("1411=101% OVER", "1411=101% ok"), ("1410=100% ok", "1410=100% OVER"),
    ("1410=100% ok", "1409=100% ok"), ("1411=101% OVER", "1411=102% OVER"),
    ("- missing", "- ok"),
])
def test_percent_check_flags_wrong_copies_and_marks_without_giving_the_answer(before, after):
    windows = flight((1, "MOTOR"))["input"]
    windows[2][-1] = None
    answer = percent.solve(windows)
    lines = answer["sheet"]["windows"]
    lines[-1] = lines[-1].replace(before, after)
    issues = percent.violations(answer, windows)
    assert any("peak" in issue for issue in issues)
    assert all("141" not in issue and "%" not in issue for issue in issues)


def test_examples_keep_v2_coverage_and_show_both_sides_of_drive_limit():
    rows = train()
    motor = flight((1, "MOTOR"), size=4)
    motor["input"][1][-1] = 1430
    role = percent.examples([*rows, motor], pilot.SCHEMA)
    answers = [json.loads(s[8:]) for s in role.splitlines() if s.startswith("Answer: ")]
    assert len(answers) == 8 and sum(a["label"] == "NO_FAULT" for a in answers) == 2
    assert {a["label"] for a in answers} == set(original.LABELS)
    assert answers[2]["label"] == "GYROSCOPE" and len(answers[2]["sheet"]["broken"]) == 2
    assert answers[4]["time_s"] == 21
    assert "1410=100% ok 16-19:1430=102% OVER" in answers[0]["sheet"]["windows"][-1]
    with pytest.raises(ValueError, match="train"):
        percent.examples([*rows, dict(motor, split="dev")], pilot.SCHEMA)


@pytest.mark.parametrize("sheet", [columns, percent])
def test_audit_aligns_spans_after_omissions_and_counts_each_error_once(sheet):
    row = flight((1, "MOTOR"), size=5)
    row["input"][-1][-1] = None
    answer = sheet.solve(row["input"])
    lines = answer["sheet"]["windows"]
    parts = lines[-1].split()
    parts[3], parts[5] = "OVER", "ok"
    parts[8] = parts[8].replace("100%", "99%") if sheet is percent else parts[8].replace("1410", "1411")
    del parts[6:8]
    lines[-1] = " ".join(parts)
    counts = scoring.audit([(row, answer, None)], sheet)
    assert counts["drive"] == dict(cells=5, over_ok=1, under_OVER=1, miscopied=1, missing=1)
    assert counts["position"]["missing"] == 0


def test_percent_repair_and_offline_paired_score(tmp_path, monkeypatch, capsys):
    row = flight((1, "MOTOR"))
    answer = percent.solve(row["input"])
    calls = []

    def fake(self, request, *, repair_invalid):
        assert not repair_invalid
        calls.append(request)
        if len(calls) == 1:
            return SimpleNamespace(parsed=columns.solve(row["input"]))
        if len(calls) == 2:
            wrong = percent.solve(row["input"])
            lines = wrong["sheet"]["windows"]
            lines[-1] = lines[-1].replace("101% OVER", "100% ok")
            return SimpleNamespace(parsed=wrong | {"label": "GPS"})
        return SimpleNamespace(parsed=answer)

    monkeypatch.setattr(pilot.Gateway, "call", fake)
    monkeypatch.setattr(pilot, "build", lambda _: [row])
    args = ["real_logs.py", "score", "dev"]
    for version, sheet in [("v2", columns), ("v3", percent)]:
        path, out = tmp_path / version, tmp_path / (version + "-pilot")
        path.write_text(sheet.INSTRUCTION)
        list(pilot.pilot([row], sheet.INSTRUCTION, out, run=True, sheet=sheet))
        args.extend([str(path), str(out), "--sheet", version] if sheet is columns
                    else ["--compare", version, str(path), str(out)])
    assert [c.trace.attempt for c in calls] == [1, 1, 2]
    feedback = calls[-1].messages[-1]["content"]
    assert "percent" in feedback and "101%" not in feedback and "1411" not in feedback
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(pilot, "Gateway", lambda *a, **kw: pytest.fail("gateway during score"))
    pilot.main()
    text = capsys.readouterr().out
    assert text.count("MARK AUDIT") == 4 and "drive 3 0 0 1 0" in text
    assert "pass_strict n=1 first_only=1 second_only=0" in text
    assert "pass_strict n=1 first_only=0 second_only=0" in text


def test_exact_pairs_by_id_include_errors_and_reject_mismatches(capsys):
    rows = [dict(flight(), task_id=str(i)) for i in range(5)]
    left = [(r, original.solve(r["input"]), None) for r in rows]
    right = [left[-1], *((r, None, "ModelTimeout") for r in reversed(rows[:-1]))]
    scoring.paired(left, right)
    assert "pass_strict n=5 first_only=4 second_only=0 p=0.125" in capsys.readouterr().out
    for bad in (right[:-1], [*right, right[0]]):
        with pytest.raises(ValueError, match="flight IDs"):
            scoring.paired(left, bad)
