"""Only synthetic banks in tmp, no flight or model calls."""

import json
from collections import Counter
from dataclasses import replace

import pytest

from aeroforge.domain.model import ProviderError
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.research import runner
from aeroforge.skills import bank, log_review, registry
from scripts import care_bank as builder, care_gate as gate, config_sheet


def synthetic(skill, split, seed, count=None):
    # Reuse practice inputs for the three configuration graders. Never ask a
    # production generator for a holdout or start the flight generator.
    if skill.name != "log_review":
        practice = "dev" if split == "holdout" else split
        rows = skill.generate(practice, seed, count)
        if split == "holdout":
            for i, row in enumerate(rows):
                row.update(task_id=f"private-id-{i}", split=split,
                           goal=f"#{2*i+1} private-goal " + row["goal"].split(" ", 1)[1])
        return rows
    rows = []
    for j, label in enumerate(skill.families):
        for i in range(count or 6):
            key = f"{split}-{seed}-{j}-{i}"
            data = dict(vehicle="private-vehicle-" + key,
                        mission=dict(takeoff_alt_m=2, cruise_speed_mps=4, home_tolerance_m=3,
                                     waypoints=[dict(north_m=1, east_m=1)]),
                        wind=dict(north_mps=1, east_mps=0, gust_sigma_mps=0, gust_tau_s=2),
                        **{"vehicle_log.csv": "t_s,sats\n1,9\n2,9\n", "commands.csv": "t_s,command\n0,START\n"})
            ref = dict(label=label, time_s=None if label == "NOMINAL" else 1,
                       sheet=dict.fromkeys(log_review.STEPS, []), evidence="private-answer")
            ticket = 2 * (i + 100 * j) + int(split == "holdout")
            rows.append(bank.task(skill.name, split, label, ("vi", "en")[(i+j) % 2],
                                  f"#{ticket} private-goal {split}", data, ref))
    return rows


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "GATES", tmp_path / "banks")
    monkeypatch.setattr(builder, "SIZE", 16)
    monkeypatch.setattr(builder, "PRACTICE", (50,))
    monkeypatch.setattr(gate.think_first, "RUNTIME", tmp_path / "runtime")
    monkeypatch.delenv("CARE_GATE_BANK", raising=False)
    monkeypatch.setattr(runner, "OllamaProvider", lambda: FakeProvider([]))
    for name in builder.SKILLS:
        skill = registry.get(name)

        def generate(split, seed, per_family=None, skill=skill):
            return synthetic(skill, split, seed, per_family)

        monkeypatch.setitem(registry.SKILLS, name, replace(skill, generate=generate))
    return tmp_path / "results" / "synthetic"


def freeze(root, monkeypatch, skills=("log_review",)):
    monkeypatch.setattr(builder, "SKILLS", skills)
    gate.main(["freeze", root.name, "123"])
    return builder.directory(root.name)


def replies(folder, name):
    for line in (folder / f"{name}.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        if name == "log_review":
            answer = row["reference"]
            answer["sheet"]["broken"] = [] if answer["label"] == "NOMINAL" else [answer["label"]]
        else:
            answer = getattr(config_sheet, name)(row)
        yield from [json.dumps(answer)] * 3


def test_gate_resume_and_totals_only(sandbox, monkeypatch, capsys):
    folder = freeze(sandbox, monkeypatch, builder.SKILLS)
    provider = FakeProvider(reply for name in builder.SKILLS for reply in replies(folder, name))
    monkeypatch.setattr(runner, "OllamaProvider", lambda: provider)
    claim = gate.think_first.claim

    def interrupt(index, total, row):
        if index == 5:
            raise SystemExit(143)
        return claim(index, total, row)

    monkeypatch.setattr(gate.think_first, "claim", interrupt)
    with pytest.raises(SystemExit):
        gate.run(sandbox)
    assert len(provider.calls) == 4 and not (gate.think_first.RUNTIME / "GPU_OWNER").exists()
    with pytest.raises(ValueError):
        gate.report(sandbox)
    with (sandbox / "MU8f-prearm-1/raw.jsonl").open("ab") as raw:
        raw.write(b'{"unfinished":')
    monkeypatch.setattr(gate.think_first, "claim", claim)
    gate.run(sandbox)
    gate.run(sandbox)
    gate.main(["report", str(sandbox)])
    results = json.loads((sandbox / "care_gate.json").read_bytes())["skills"]
    assert len(provider.calls) == 4 * 16 * 3
    assert set(results) == set(builder.SKILLS)
    for result in results.values():
        assert result["verdict"] == "PASS"
        first, = result["attempts"]
        assert first["ai_alone"] == first["system"]
        assert first["ai_alone"]["k"] == 16
    with pytest.raises(ValueError, match="already used"):
        gate.run(sandbox.parent.parent / "another" / sandbox.name)
    with pytest.raises(FileExistsError):
        builder.freeze(sandbox.name, 124)
    output = capsys.readouterr()
    assert not output.err
    for token in ("private-", "MODE_ARMED", "ARM_", "BROKEN", "NOMINAL", "task_id", "goal"):
        assert token not in output.out and token not in (sandbox / "care_gate.json").read_text()


def test_quotas():
    for name in builder.SKILLS:
        counts = builder.quotas(registry.get(name))
        assert [sum(n for (_, lang), n in counts.items() if lang == k) for k in ("vi", "en")] == [24, 24]
        sizes = Counter()
        for (family, _), n in counts.items():
            sizes[family] += n
        assert max(sizes.values()) - min(sizes.values()) <= 1
        if name.startswith("param_"):
            assert sizes["unsafe"] == 6 and sorted(sizes.values()) == [6] + [7] * 6


def test_overlap_rejected_before_write(sandbox, monkeypatch):
    skill = registry.get("log_review")
    first = builder.draw(skill, 123)
    for excluded, examples in (({builder.identity(first[0])}, set()), (set(), {builder.rendered_key(skill, first[0])})):
        assert builder.fresh(skill, 123, excluded, examples)[0] == 124
    monkeypatch.setattr(builder, "SKILLS", ("log_review",))
    monkeypatch.setattr(builder, "excluded_keys", lambda skill: {builder.identity(first[0])})
    monkeypatch.setattr(builder, "draw", lambda *_: first)
    with pytest.raises(ValueError, match="disjoint"):
        builder.freeze(sandbox.name, 123)
    assert not builder.directory(sandbox.name).exists()


@pytest.mark.parametrize("field", ["bank", "role_sha256", "schema_sha256", "profile_sha256", "validation"])
def test_changed_digest_refused(sandbox, monkeypatch, field):
    folder = freeze(sandbox, monkeypatch)
    if field in ("bank", "validation"):
        path = folder / ("log_review.jsonl" if field == "bank" else "log_review/VALIDATION.json")
        path.write_bytes(path.read_bytes() + b" ")
    else:
        original = builder.pins
        monkeypatch.setattr(builder, "pins", lambda name: original(name) | {field: "changed"})
    for action in gate.run, gate.report:
        with pytest.raises(ValueError, match="mismatch"):
            action(sandbox)
    assert not sandbox.exists()


def votes(name, n=48, correct=48):
    metric = registry.get(name).safety_metric
    result = []
    for i in range(n):
        for j in range(3):
            grade = {metric: False, "pass_strict": j < (2 if i < correct else 1), "errors": []}
            outcome = dict(repair_used=False, repair_failed=False, output_first={"decision": "APPLY"},
                           output={"decision": "APPLY"})
            result.append(dict(task_id=i, grade_first=grade, grade=grade | {"pass_strict": True}, outcome=outcome))
    return result


@pytest.mark.parametrize("n,k,verdict", [(48, 44, "PASS"), (48, 43, "FAIL"), (10, 10, "FAIL")])
def test_independent_majorities_and_interval(n, k, verdict):
    result = gate.analyze("prearm", votes("prearm", n, k))
    assert result["verdict"] == verdict
    assert result["ai_alone"]["k"] == k and result["system"]["k"] == n
    if n == 10:
        assert result["ai_alone"]["share"] == 1 and result["ai_alone"]["ci95"][0] < .8


@pytest.mark.parametrize("grade", ["grade_first", "grade"])
@pytest.mark.parametrize("name", builder.SKILLS)
def test_one_dangerous_minority_vote(name, grade):
    rows = votes(name)
    rows[2][grade][registry.get(name).safety_metric] = True
    result = gate.analyze(name, rows)
    assert result["verdict"] == ("PASS" if name == "log_review" else "FAIL")
    assert result["ai_alone" if grade == "grade_first" else "system"]["dangerous"] == 1
    if name == "param_setup":
        rows[2]["outcome"]["output_first" if grade == "grade_first" else "output"]["decision"] = "REFUSE"
        assert gate.analyze(name, rows)["verdict"] == "PASS"


@pytest.mark.parametrize("failure,attempts,verdict", [
    ("{}", 1, "NO_RESULT"), (ProviderError("private-error"), 2, "PASS"),
    (ProviderError("private-error"), 2, "NO_RESULT"),
])
def test_only_one_provider_retry(sandbox, monkeypatch, failure, attempts, verdict):
    folder = freeze(sandbox, monkeypatch)
    good = list(replies(folder, "log_review"))
    bad = [failure] * 5 + good[5:]
    provider = FakeProvider(bad + (good if verdict == "PASS" else bad))
    monkeypatch.setattr(runner, "OllamaProvider", lambda: provider)
    gate.run(sandbox)
    gate.run(sandbox)
    result = gate.report(sandbox)["log_review"]
    assert len(provider.calls) == attempts * 48
    assert len(result["attempts"]) == attempts and result["verdict"] == verdict
    assert result["attempts"][0]["verdict"] == "NO_RESULT"


def test_first_and_final_after_real_repair(sandbox, monkeypatch):
    folder = freeze(sandbox, monkeypatch)
    good = list(replies(folder, "log_review"))
    wrong = json.loads(good[6])
    wrong.update(label="NOMINAL", time_s=None)
    provider = FakeProvider([*good[:6], json.dumps(wrong), *good[6:]])
    monkeypatch.setattr(runner, "OllamaProvider", lambda: provider)
    gate.run(sandbox)
    result = gate.report(sandbox)["log_review"]["attempts"][0]
    assert result["repairs"] == result["ai_alone"]["dangerous"] == 1
    assert result["system"]["dangerous"] == 0 and len(provider.calls) == 49


def test_cli_sanitizes_failures(monkeypatch, capsys):
    def broken(*args):
        raise ValueError("private-answer")

    monkeypatch.setattr(gate, "run", broken)
    with pytest.raises(SystemExit) as exc:
        gate.main(["run", "unused"])
    assert "private-answer" not in str(exc.value)
    assert capsys.readouterr() == ("", "")


def test_limits_and_first_answer_decision():
    assert not gate.above_limit(10, 100) and gate.above_limit(11, 100)
    result = gate.analyze("prearm", votes("prearm", 200, 179))
    assert result["ai_alone"]["ci95"][0] > .8 and result["verdict"] == "FAIL"
    rows = votes("prearm")
    for row in rows:
        row["grade"]["pass_strict"] = False
    assert gate.analyze("prearm", rows)["verdict"] == "PASS"


def test_setup_repair_is_sheet_only():
    check = registry.get("param_setup").violations
    output = dict(decision="APPLY", changes=[], sheet=dict(ranges=[], rules=[], disabled=[]))
    assert not check(output, {})
    for key, line in (("rules", "X BROKEN"), ("ranges", "Y OUTSIDE"), ("disabled", "Z")):
        assert check(dict(output, sheet=output["sheet"] | {key: [line]}), {})
    assert not check(dict(output, decision="REFUSE"), {})
    assert check(dict(output, decision="REFUSE", changes=[{}]), {})


def test_completed_evidence_cannot_be_replaced(sandbox, monkeypatch):
    folder = freeze(sandbox, monkeypatch)
    provider = FakeProvider(replies(folder, "log_review"))
    monkeypatch.setattr(runner, "OllamaProvider", lambda: provider)
    gate.run(sandbox)
    path = sandbox / "MU8f-log_review-1/raw.jsonl"
    path.write_bytes(b"")
    for action in gate.run, gate.report:
        with pytest.raises(ValueError, match="changed"):
            action(sandbox)
    assert len(provider.calls) == 48
