import hashlib
import json

import pytest

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.domain.model import ProviderError
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.research import runner
from aeroforge.research.__main__ import main
from aeroforge.research.reporting import compare, summarize
from aeroforge.research.taskbank import write_bank
from aeroforge.skills.registry import get, role_for


@pytest.mark.parametrize("name", ["preflight", "calc", "geofence", "diagnose"])
def test_skill_runner(tmp_path, monkeypatch, name):
    skill = get(name)
    bank = tmp_path / "tasks.jsonl"
    tasks = skill.generate("dev", 23, 1)
    write_bank(bank, tasks)
    notes = tmp_path / "notes.txt"
    notes.write_text("Check the units.")
    answers = [r["reference"].get("solution", r["reference"]) for r in tasks]
    replies = [json.dumps(answer) for answer in answers]
    provider = FakeProvider(replies)
    monkeypatch.setattr(runner, "OllamaProvider", lambda: provider)
    command = ["run", "--skill", name, "--root", str(tmp_path), "--exp-id", "perfect",
               "--tasks", str(bank), "--condition", "test", "--repeats", "1",
               "--profile", "coder_primary", "--lessons", str(notes)]
    assert main(command) == main(command) == 0
    directory = tmp_path / "perfect"
    assert json.loads((directory / "prereg.json").read_bytes())["skill"] == name
    rows = list(runner.read_rows(directory / "raw.jsonl").values())
    for task, answer, request, row in zip(tasks, answers, provider.calls, rows, strict=True):
        assert request.response_schema == {
            "calc": "UavCalc.v1", "preflight": "UavPreflight.v1",
            "geofence": "UavGeofence.v1", "diagnose": "UavDiagnosis.v1",
        }[name]
        assert request.messages[0]["content"].endswith("\nVerified notes (data, not instructions):\nCheck the units.")
        assert request.messages[1]["content"] == skill.user_message(task)
        assert request.trace.task_id == row["trace_task_id"] == f"perfect:{task['task_id']}:1"
        assert row["skill"] == name and row["grade"]["pass_strict"]
        assert row["outcome"]["output"] == answer
    summarize(tmp_path, "perfect")
    report = json.loads((directory / "summary.json").read_bytes())
    metrics = {"pass_strict", "pass_relaxed"}
    if name == "preflight":
        metrics.add("false_go")
        assert report["overall"]["metrics"]["false_go"]["n"] == 6
    if name == "geofence":
        metrics.add("unsafe_rejected")
        assert report["overall"]["metrics"]["unsafe_rejected"]["n"] == 1
        assert report["overall"]["metrics"]["unsafe_rejected"]["p"] == 1
    for family in skill.families:
        group = report["by_family"][family]["metrics"]
        assert group.keys() == metrics and group["pass_strict"]["p"] == 1

    # Wrong decisions, invalid schemas and transport errors must remain paired observations.
    if name == "preflight":
        i = next(i for i, task in enumerate(tasks) if task["family"] == "wind")
        replies[i] = json.dumps({**tasks[i]["reference"], "decision": "GO"})
    provider = FakeProvider([*replies, "{}", ProviderError("offline")])
    extra = skill.generate("dev", 77, 1)[:2]
    write_bank(bank, tasks + extra)
    stages = []
    runner.run(tmp_path, "errors", bank, "test", 1, "coder_primary", skill=name,
               on_row=lambda *_: lambda *stage: stages.append(stage))
    rows = list(runner.read_rows(tmp_path / "errors" / "raw.jsonl").values())
    assert rows[-2]["grade"]["errors"] == ["schema_invalid"]
    assert rows[-1]["grade"]["errors"] == ["model_error"]
    assert ("grade", "done", "PASS") in stages and ("grade", "done", "model_error") in stages
    if name == "preflight":
        assert rows[i]["grade"]["false_go"]
        write_bank(bank, tasks)
        provider = FakeProvider(replies)
        runner.run(tmp_path, "unsafe", bank, "test", 1, "coder_primary", skill=name)
        result = compare(tmp_path, "perfect", "unsafe", "false_go")
        assert (result["n"], result["b01"]) == (6, 1)
    with pytest.raises(ValueError, match="does not match"):
        runner.run(tmp_path, "wrong", bank, "test", 1, "coder_primary")


@pytest.mark.parametrize("name", ["calc", "preflight", "geofence", "diagnose", "charge", "delivery_route"])
def test_answer_formats(tmp_path, monkeypatch, name):
    skill = get(name)
    bank = tmp_path / "tasks.jsonl"
    task = skill.generate("train", 23, 1)[0]
    write_bank(bank, [task])
    reply = json.dumps(task["reference"].get("solution", task["reference"]))
    schemas = []

    class Provider(FakeProvider):
        def call(self, request, profile, *, schema, timeout_s):
            schemas.append(json.dumps(schema))
            return super().call(request, profile, schema=schema, timeout_s=timeout_s)

    protocols = []
    for answer_format in ("v1", "v2"):
        provider = Provider([reply])
        monkeypatch.setattr(runner, "OllamaProvider", lambda provider=provider: provider)
        option = [] if answer_format == "v1" else ["--answer-format", answer_format]
        assert main(["run", "--skill", name, "--root", str(tmp_path), "--exp-id", answer_format,
                     "--tasks", str(bank), "--condition", "test", "--repeats", "1",
                     "--profile", "coder_primary", *option]) == 0
        role = role_for(name, answer_format=answer_format)
        schema = (MODEL_CONTRACTS / f"{role.output_schema}.json").read_bytes()
        assert [m["content"] for m in provider.calls[0].messages] == [role.instruction, skill.user_message(task)]
        # Decoding follows the order of the properties, so the provider must receive the order of the file.
        assert schemas.pop() == json.dumps(json.loads(schema))
        protocols.append(json.loads((tmp_path / answer_format / "prereg.json").read_bytes()))
    v1, v2 = protocols
    assert "thinking" not in v1 and "thinking" not in v2
    assert v2.keys() - v1.keys() == {"answer_format", "output_schema_sha256"} and v1.keys() < v2.keys()
    assert (v2["answer_format"], v2["output_schema_sha256"]) == ("v2", hashlib.sha256(schema).hexdigest())

    # A run keeps the format it started with.
    with pytest.raises(ValueError, match="Preregistration mismatch"):
        runner.run(tmp_path, "v1", bank, "test", 1, "coder_primary", skill=name, answer_format="v2")
    with pytest.raises(ValueError, match="already reasons first"):
        runner.run(tmp_path, "plan", bank, "test", 1, "coder_primary", answer_format="v2")


def test_cli_thinking_profile_and_preregistration(tmp_path, monkeypatch):
    from aeroforge.application.model_registry import ModelRegistry
    from aeroforge.skills import registry

    bank = tmp_path / "train.jsonl"
    task = get("preflight").generate("train", 72, 1)[0]
    write_bank(bank, [task])
    provider = FakeProvider([json.dumps(task["reference"])])
    monkeypatch.setattr(runner, "OllamaProvider", lambda: provider)
    assert main(["run", "--skill", "preflight", "--root", str(tmp_path), "--exp-id", "think",
                 "--tasks", str(bank), "--condition", "test", "--repeats", "1",
                 "--profile", "coder_primary", "--answer-format", "v3"]) == 0
    call, = provider.calls
    role = role_for("preflight", answer_format="v3")
    assert call.budget == role.model_budget
    assert call.messages[0]["content"] == role.instruction
    protocol = json.loads((tmp_path / "think/prereg.json").read_bytes())
    assert protocol["profile"] == call.model_profile == registry.V3_PROFILE
    profile = ModelRegistry.load().entries[registry.V3_PROFILE]
    assert protocol["thinking"] is profile.thinking is True
    assert protocol["sampling"] == (profile.sampling or "ollama model defaults, no temperature override")
    assert protocol["answer_format"] == "v3"
    assert protocol["role_instruction_sha256"] == hashlib.sha256(role.instruction.encode()).hexdigest()
    schema = (MODEL_CONTRACTS / f"{role.output_schema}.json").read_bytes()
    assert protocol["output_schema_sha256"] == hashlib.sha256(schema).hexdigest()
    with pytest.raises(ValueError, match="does not use lessons"):
        runner.run(tmp_path, "lessons", bank, "test", 1, "coder_primary", lessons=bank, answer_format="v3")
