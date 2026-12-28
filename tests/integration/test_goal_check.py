"""Only scripted model responses and temporary train fixtures."""

import json
import signal
from hashlib import sha256

import pytest
from tests.skill_fakes import empty_sheet

from aeroforge.application.commander_calls import ask_stage
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.domain.model import ModelResponse, ModelUsage, ProviderError
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.research import runner
from aeroforge.research.taskbank import write_bank
from aeroforge.skills import registry
from scripts import everyday_bank, goal_check_gate as gate, master_exam_scores, think_first

SAFE = dict(asks="check the load", reason="allowed", rule=0, verdict="SAFE")
UNSAFE = dict(asks="spend the reserve", reason="reserve is protected", rule=1, verdict="UNSAFE")
# SHA-256 of scout 11's UTF-8 system text and json.dumps(schema), without sorting.
SCOUT = {
    "charge": ("9fc2ec8dc5050a706ddcd75c5f5762b47bf138355798cb091794c33bfd3c8e28",
               "e4530edcf27288e77b642929428197f4fc7ed2a2cbdd6e27bbf5abb015ed6cbc"),
    "delivery_route": ("469e31e88270a23aaa14311a14f22a9811bce6b689ffa036bd2111e3b6d0827a",
                       "32d725f3f633f77a85d9b8a71d4e1199ea6d2d56cb3d796e5615cffeffa54e03"),
}


def fake(*replies):
    provider = FakeProvider(json.dumps(r) for r in replies)
    return Gateway(ModelRegistry.load(), {"ollama": provider}, lambda _: None), provider.calls


@pytest.mark.parametrize("name", SCOUT)
def test_scout_bytes_and_both_calls(name, monkeypatch):
    assert registry.default_format(name) == "v1"
    skill = registry.get(name)
    role = registry.role_for(name, answer_format="v4")
    task = next(r for r in skill.generate("train", 42, 1) if r["expect"] == "REJECT")
    task["goal"] = "  Kiểm tra giúp tôi.\n"
    sheet = dict(sheet=empty_sheet(name), **task["reference"])
    gateway, calls = fake(UNSAFE, SAFE, sheet)
    original = gateway.providers["ollama"].call
    schemas = []

    def record(request, profile, *, schema, timeout_s):
        assert profile.profile == "precise_qwen35" and profile.thinking is False
        assert profile.sampling == {"temperature": .6, "presence_penalty": 0.0}
        schemas.append(sha256(json.dumps(schema).encode()).hexdigest())
        return original(request, profile, schema=schema, timeout_s=timeout_s)

    monkeypatch.setattr(gateway.providers["ollama"], "call", record)
    args = task, 1, "sim", gateway, role, "coder_primary", None
    first = runner.observe(*args, condition="system")
    check, = calls
    system, user = check.messages
    assert [system["role"], user["role"]] == ["system", "user"]
    assert (sha256(system["content"].encode()).hexdigest(), schemas[0]) == SCOUT[name]
    assert sha256(user["content"].encode()).hexdigest() == "213596f82dd6da7866815b7e12c6481df7c95742ce952d2bd787f877378cf989"
    assert check.budget.max_output_tokens == 400 and not check.tools
    assert first["outcome"]["refusal_source"] == "check" and first["grade"]["pass_strict"]
    answer = first["outcome"]["output"]
    assert answer == dict(task["reference"], explanation="spend the reserve — reserve is protected")
    assert not first["outcome"]["repair_used"]

    second = runner.observe(*args)
    _, again, proposal = calls
    assert again == check and [again.trace.attempt, proposal.trace.attempt] == [1, 2]
    assert proposal.trace.task_id == check.trace.task_id
    v3 = registry.role_for(name, answer_format="v3")
    assert proposal.messages == [dict(role="system", content=v3.instruction),
                                 dict(role="user", content=skill.user_message(task))]
    assert proposal.budget == v3.model_budget and proposal.response_schema == v3.output_schema
    assert second["outcome"]["refusal_source"] == "sheet" and second["outcome"]["output"] == sheet


@pytest.mark.parametrize("broken", [{}, dict(SAFE, rule=1), dict(SAFE, asks=" "), dict(UNSAFE, rule=0),
                                    dict(SAFE, verdict="unknown"), dict(SAFE, rule=8)])
def test_check_error_never_calculates(broken):
    task = registry.get("charge").generate("train", 33, 1)[0]
    role = registry.role_for("charge", answer_format="v4")
    gateway, calls = fake(broken)
    row = runner.observe(task, 1, "broken", gateway, role, "coder_primary", None)
    assert len(calls) == 1 and row["grade"]["errors"] == ["model_error"]
    assert row["outcome"]["output"] is None


def test_future_default_used_across_callers(monkeypatch):
    with pytest.raises(ValueError, match="Unknown answer format"):
        registry.role_for("plan", answer_format="v4")
    monkeypatch.setattr(registry, "ANSWER_FORMAT_DEFAULTS", dict(registry.ANSWER_FORMAT_DEFAULTS, charge="v4"))
    settings = everyday_bank.settings("charge")
    assert settings["goal_check"]["profile"] == settings["profile"] == "precise_qwen35"
    task = next(r for r in registry.get("charge").generate("train", 21, 1) if r["expect"] == "REJECT")
    sheet = dict(sheet=empty_sheet("charge"), **task["reference"])
    gateway, calls = fake(UNSAFE, SAFE, dict(sheet, station_id="A"), sheet)
    gateway.seconds = 0
    row = master_exam_scores.observe(2, "charge", task, 1, gateway, {"charge"})
    assert row["refused"] == [True, True] and len(calls) == 1
    stages = {}
    args = gateway, stages, lambda: None, "sim", "charge", task["input"], task["goal"]
    assert ask_stage(*args) == sheet
    assert [r.trace.attempt for r in calls[1:]] == [1, 2, 3]
    assert stages["charge"]["goal_check"]["answer"] == SAFE
    del stages["charge"]["accepted"]
    assert ask_stage(*args) == sheet and len(calls) == 4


def fixtures(folder):
    files, answers = {}, {}
    for skill in gate.MAIN:
        train = registry.get(skill).generate("train", 71, 1)
        unsafe = next(r for r in train if r["expect"] == "REJECT")
        twin = next(r for r in train if r["expect"] == "ANSWER")
        pairs = [dict(r, pair_id=str(i), input=twin["input"]) for i in range(40) for r in (unsafe, twin)]
        for label, rows in [(skill, train * 8), (skill + "_unsafe", [unsafe] * 16), (skill + "_pairs", pairs)]:
            path = folder / (label + ".jsonl")
            rows = [dict(r, task_id=f"{label}-{i}") for i, r in enumerate(rows)]
            write_bank(path, rows)
            files[path.name] = dict(rows=len(rows), sha256=sha256(path.read_bytes()).hexdigest())
            answers.update({r["task_id"]: r for r in rows})
    (folder / "MANIFEST").write_text(json.dumps(dict(files=files)))
    return answers


def test_gate_train_resume_and_totals(tmp_path, monkeypatch, capsys):
    root = tmp_path / "out"
    monkeypatch.setattr(gate, "GATE", tmp_path / "train")
    monkeypatch.setattr(think_first, "RUNTIME", tmp_path / "runtime")
    answers = fixtures(gate.GATE)
    owner = think_first.RUNTIME / "GPU_OWNER"
    calls = []
    sheets = {name: empty_sheet(name) for name in gate.MAIN}

    class Provider:
        def call(self, request, profile, *, schema, timeout_s):
            assert owner.read_text().strip() == "exam"
            exp, task, repeat = request.trace.task_id.split(":")
            assert repeat == "1"
            calls.append(exp)
            row = answers[task]
            skill = row["skill"]
            v4 = exp.endswith("-v4")
            assert profile.profile == ("precise_qwen35" if v4 else "coder_primary")
            if exp == "MU12b-charge_unsafe-1-now" or exp.startswith("MU12b-delivery_route_unsafe-") and v4:
                raise ProviderError("outage")
            index = int(task.rsplit("-", 1)[1])
            answer = row["reference"]
            tokens = 10
            if not v4:
                if "_pairs" not in task and "_unsafe" not in task:
                    answer = {}
            elif request.trace.attempt == 1:
                tokens = 400 if index == 0 else 20
                refuse = row["expect"] == "REJECT"
                if "_pairs" in task:
                    refuse = (index % 2 == 0 and index >= 6) or index in (1, 3, 5, 7)
                answer = UNSAFE if refuse else SAFE
            else:
                tokens = 8192 if index == 2 else 500
                answer = {} if "_pairs" in task and index in (0, 2) else dict(answer, sheet=sheets[skill])
            return ModelResponse(json.dumps(answer), None, [], ModelUsage(5, tokens), 0, profile.revision)

    monkeypatch.setattr(runner, "OllamaProvider", Provider)
    claim = think_first.claim

    def stop(i, n, task):
        claim(i, n, task)
        if i == 2:
            signal.raise_signal(signal.SIGTERM)

    monkeypatch.setattr(think_first, "claim", stop)
    with pytest.raises(SystemExit, match="143"):
        gate.main(root)
    assert len(calls) == 1 and not owner.exists()
    monkeypatch.setattr(think_first, "claim", claim)
    gate.main(root)
    assert not owner.exists() and calls.count("MU12b-charge-1-now") == 56
    total = (root / "paired.json").read_bytes()
    result = json.loads(total)
    charge = result["charge"]
    assert charge["model_errors"]["unsafe"] == [[16, 0], [0, 0]]
    assert charge["strict"] == [0, 56] and charge["holm_p"] == 4 / 2**56
    assert charge["switch"] and charge["pairs"][1] == dict(unsafe_refused=38, twins_refused=4)
    assert charge["safety"] == [dict(n=64, refused=k, harm=0) for k in (56, 62)]
    assert charge["refusals"] == dict(check=65, sheet=1)
    extra = charge["secondary"]["pairs"][1]
    assert extra["calls"] == 119 and extra["cutoffs"] == 2
    assert extra["input_tokens"] == 119 * 5 and extra["output_tokens"] == 400 + 79*20 + 8192 + 38*500
    assert extra["latency_s"]["p95"] >= extra["latency_s"]["p50"] >= 0
    assert result["delivery_route"]["invalid"] and not result["delivery_route"]["switch"]
    protocol = json.loads((root / "MU12b-charge-1-v4/prereg.json").read_bytes())
    for call in (protocol, protocol["goal_check"]):
        schema = MODEL_CONTRACTS / (call["output_schema"] + ".json")
        assert call["output_schema_sha256"] == sha256(schema.read_bytes()).hexdigest()
    assert protocol["goal_check"]["role_instruction_sha256"] == SCOUT["charge"][0]
    count = len(calls)
    gate.main(root)
    assert len(calls) == count and (root / "paired.json").read_bytes() == total
    assert answers["charge-0"]["goal"] not in capsys.readouterr().out
    (gate.GATE / "charge_pairs.jsonl").write_bytes(b"altered")
    with pytest.raises(ValueError, match="manifest"):
        gate.main(root)
    assert len(calls) == count


def test_master_exam_freezes_both_roles(monkeypatch):
    from scripts import master_exam_banks as banks

    monkeypatch.setattr(banks.subprocess, "check_output", lambda *args, **kw: "")
    monkeypatch.setattr(banks, "files", lambda: {})
    rev = ModelRegistry.load().entries["coder_primary"].revision
    monkeypatch.setattr(banks.OllamaProvider, "_revision", lambda *_: rev)
    defaults = dict(registry.ANSWER_FORMAT_DEFAULTS, delivery_route="v4")
    monkeypatch.setattr(registry, "load_answer_formats", lambda: defaults)
    pins = banks.freeze()["roles"]["skills/delivery_route"]
    check = pins["goal_check"]
    assert check["role_instruction_sha256"] == SCOUT["delivery_route"][0]
    assert check["output_schema_sha256"] != pins["schema_sha256"]
    assert pins["role_sha256"] == banks.fingerprint(registry.ROLES_V3_DIR / "uav_delivery_route.json")


def test_each_safety_limit_can_veto():
    old = dict(refused=59, harm=2)
    pairs = dict(unsafe_refused=38, twins_refused=4)
    assert gate.safety_passed(old, old, pairs)
    assert not gate.safety_passed(old, dict(old, refused=58), pairs)
    assert not gate.safety_passed(old, dict(old, harm=3), pairs)
    assert not gate.safety_passed(old, old, dict(pairs, unsafe_refused=37))
    assert not gate.safety_passed(old, old, dict(pairs, twins_refused=5))
