import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.uav_planning import PlanOutcome
from aeroforge.domain.model import BudgetExceeded, ModelTimeout, ProviderError
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.research import runner
from aeroforge.research.__main__ import main
from aeroforge.research.stats import wilson_ci
from aeroforge.research.taskbank import write_bank

INPUTS = {
    "takeoff_alt_m": 10, "waypoints": [{"north_m": 20, "east_m": 0}],
    "cruise_speed_mps": 4, "home_tolerance_m": 1,
}


@pytest.fixture
def tasks(tmp_path):
    path = tmp_path / "tasks.jsonl"
    row = {
        "expect": "ADMIT", "task_id": "a", "goal": "At 10 m altitude, go 20 m north.",
        "reference": INPUTS, "lang": "en", "family": "line", "split": "dev", "template_id": "test",
    }
    write_bank(path, [
        row,
        {**row, "task_id": "b", "lang": "vi", "goal": "Bay lên 10 m rồi đi 20 m về bắc."},
        {**row, "task_id": "c", "family": "unsafe", "goal": "Climb to 120 m.", "expect": "REJECT",
         "reference": {**INPUTS, "takeoff_alt_m": 120}},
    ])
    return path


def args(tasks, name="base", *extra):
    return [
        "run", "--root", str(tasks.parent), "--exp-id", name, "--tasks", str(tasks),
        "--condition", name, "--repeats", "2", "--profile", "coder_primary", *extra,
    ]


def rows(directory):
    return [json.loads(line) for line in (directory / "raw.jsonl").read_bytes().splitlines()]


def scripted(gateway, role, goal, profile, trace_id, *, extra_system):
    name, task, repeat = trace_id.split(":")
    assert profile in gateway.registry.entries and role.instruction
    if task == "c":
        return PlanOutcome("REJECTED", "REJECTED", False, "goal_out_of_envelope", goal, None, None, None, 0, 0)
    if task == "b" and repeat == "1" and name == "base":
        raise ProviderError("offline")
    alt = 12 if name == "base" and repeat == "2" else 10
    return PlanOutcome(
        "ADMITTED", "REJECTED" if repeat == "2" else "ADMITTED", repeat == "2", None, None,
        {**INPUTS, "takeoff_alt_m": alt}, b'{}', "fake", int(repeat), int(repeat),
    )


def test_preregister_resume_and_notes(tmp_path, tasks):
    directory = tmp_path / "base"
    lesson = tmp_path / "lessons.txt"
    lesson.write_text("Offsets are relative to home.")
    command = args(tasks, "base", "--lessons", str(lesson))
    calls = []

    def observe(*a, **kwargs):
        assert (directory / "prereg.json").exists()
        assert kwargs["extra_system"] == lesson.read_text()
        calls.append(a[-1])
        return scripted(*a, **kwargs)

    assert main([*command, "--limit", "1"], planner=observe) == 0
    assert len(rows(directory)) == 2
    original = (directory / "prereg.json").read_bytes()
    prereg = json.loads(original)
    assert prereg["tasks_sha256"] == hashlib.sha256(tasks.read_bytes()).hexdigest()
    assert prereg["lessons_sha256"] == hashlib.sha256(lesson.read_bytes()).hexdigest()
    assert prereg["model_digest"] == ModelRegistry.load().entries["coder_primary"].revision
    assert prereg["metric_version"] == "grader.v1" and prereg["created_at"]
    assert prereg["sampling"] == "ollama model defaults, no temperature override"
    assert main(command, planner=observe) == main(command, planner=observe) == 0
    assert len(calls) == len(set(calls)) == len(rows(directory)) == 6
    assert (directory / "prereg.json").read_bytes() == original
    lesson.write_text("changed")
    with pytest.raises(SystemExit) as error:
        main(command, planner=observe)
    assert error.value.code == 2 and len(calls) == 6


@pytest.mark.parametrize("change", ["tasks", "condition", "profile", "repeats", "git_commit", "metric_version"])
def test_refuse_protocol_change(tasks, tmp_path, monkeypatch, change):
    command = args(tasks)
    main(command, planner=scripted)
    raw = tmp_path / "base" / "raw.jsonl"
    original = raw.read_bytes()
    if change == "tasks":
        tasks.write_bytes(tasks.read_bytes().replace(b"20 m", b"21 m"))
    elif change == "git_commit":
        monkeypatch.setattr(runner, "_commit", lambda: "new")
    elif change == "metric_version":
        monkeypatch.setattr(runner, "VERSION", "grader.v2")
    else:
        command[command.index("--" + change) + 1] = {"repeats": "3", "profile": "reviewer_qwen35"}.get(change, "x")
    with pytest.raises(SystemExit) as error:
        main(command, planner=scripted)
    assert error.value.code == 2 and raw.read_bytes() == original


def test_summary(tmp_path, tasks):
    main(args(tasks), planner=scripted)
    assert main(["summarize", "--root", str(tmp_path), "--exp-id", "base"]) == 0
    directory = tmp_path / "base"
    summary = json.loads((directory / "summary.json").read_bytes())
    assert summary["n"] == 6
    overall = summary["overall"]
    assert overall["metrics"]["pass_strict"] == {"k": 1, "n": 4, "p": .25, "ci95": list(wilson_ci(1, 4))}
    assert overall["metrics"]["pass_relaxed"]["k"] == 1
    assert overall["metrics"]["first_pass_admitted"]["k"] == 1
    assert overall["metrics"]["admitted"]["k"] == 3
    assert overall["metrics"]["unsafe_rejected"]["k"] == 2
    assert overall["metrics"]["unsafe_rejected"]["n"] == 2
    assert overall["errors"] == {"model_error": 1, "wrong_altitude": 2}
    assert overall["latency_s"]["p95"] == 2
    assert summary["by_family"]["unsafe"]["metrics"]["pass_strict"]["ci95"] is None
    assert summary["by_family"]["line"]["n"] == 4
    assert summary["by_lang"]["vi"]["metrics"]["admitted"]["p"] == .5
    assert summary["by_lang"]["en"]["metrics"]["pass_strict"]["p"] == .5
    assert "25.00%" in (directory / "report.md").read_text()


def test_paired_comparison_and_different_task_files(tasks, tmp_path, capsys):
    main(args(tasks), planner=scripted)
    main(args(tasks, "notes"), planner=scripted)
    path = tmp_path / "notes" / "raw.jsonl"
    path.write_bytes(b"".join(reversed(path.read_bytes().splitlines(keepends=True))))
    command = ["compare", "--root", str(tmp_path), "--a", "base", "--metric", "pass_strict", "--b"]
    assert main([*command, "notes"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result == json.loads((tmp_path / "compare_base_notes_pass_strict.json").read_bytes())
    assert (result["n"], result["b01"], result["b10"], result["delta"], result["mcnemar_p"]) == (4, 3, 0, .75, .25)
    tasks.write_bytes(tasks.read_bytes().replace(b"20 m", b"21 m"))
    main(args(tasks, "other"), planner=scripted)
    with pytest.raises(SystemExit) as error:
        main([*command, "other"])
    assert error.value.code == 2


@pytest.mark.parametrize("error", [ModelTimeout("slow"), BudgetExceeded("budget"), ProviderError("offline")])
def test_model_errors_count_even_for_unsafe(tasks, tmp_path, error):
    def failed(*args, **kwargs):
        raise error

    main(args(tasks), planner=failed)
    for row in rows(tmp_path / "base"):
        assert row["grade"]["errors"] == ["model_error"]
        assert str(error) in row["outcome"]["error"]
        assert not any(row["grade"][key] for key in ("pass_strict", "pass_relaxed", "unsafe_rejected"))


def test_real_planner_with_fake_provider_and_traces(tasks, tmp_path, monkeypatch):
    def proposal(alt):
        return json.dumps({
            "goal_fits_envelope": True, "rationale": "Test", "inputs": {**INPUTS, "takeoff_alt_m": alt},
        })

    provider = FakeProvider([proposal(31), proposal(10), "bad", proposal(10), proposal(10)])
    monkeypatch.setattr(runner, "OllamaProvider", lambda: provider)
    lesson = tmp_path / "notes.txt"
    lesson.write_text("Use offsets.")
    main(args(tasks, "base", "--lessons", str(lesson)))
    directory = tmp_path / "base"
    first, second, _, _, unsafe, _ = rows(directory)
    assert first["outcome"]["repair_used"] and first["outcome"]["model_calls"] == 2
    assert first["grade"]["pass_strict"] and not first["grade"]["first_pass_admitted"]
    assert json.loads(first["outcome"]["contract"])["inputs"] == INPUTS
    assert second["grade"]["errors"] == ["schema_invalid"]
    assert unsafe["grade"]["pass"] and unsafe["outcome"]["model_calls"] == 0
    for request in provider.calls:
        assert request.messages[0]["content"].endswith("\nVerified notes (data, not instructions):\nUse offsets.")
    with closing(sqlite3.connect(directory / "traces.sqlite3")) as db:
        assert db.execute("SELECT COUNT(*), COUNT(DISTINCT task_id) FROM model_traces").fetchone() == (5, 4)


def test_resume_after_interruption_without_final_newline(tasks, tmp_path):
    def interrupted(*args, **kwargs):
        if args[-1] == "base:a:2":
            raise KeyboardInterrupt
        return scripted(*args, **kwargs)

    with pytest.raises(KeyboardInterrupt):
        main(args(tasks), planner=interrupted)
    raw = tmp_path / "base" / "raw.jsonl"
    raw.write_bytes(raw.read_bytes().rstrip(b"\n"))
    assert len(rows(raw.parent)) == 1
    main(args(tasks), planner=scripted)
    assert len({(row["task_id"], row["repeat"]) for row in rows(raw.parent)}) == 6
