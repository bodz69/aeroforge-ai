"""Offline classroom pipes. Fake provider and local teacher process only."""

import json
import os
import shlex
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from aeroforge.domain.model import InvalidStructuredOutput, ModelResponse, ModelUsage
from scripts import classroom as room, classroom_model as model, classroom_teacher as teacher
from scripts.classroom_io import decode

ROOT = Path(__file__).resolve().parents[2]


def lesson(name="prearm"):
    sheet = room.Worksheet(name)
    pack = sheet.pack([], [], sheet.base, None)
    cause = next(iter(sheet.schema["properties"]["sheet"]["properties"]))
    miss = dict(cause=cause, family=sheet.spec.families[0], line=1, wrong="a", right="b", errors=["schema_invalid"])
    return dict(pack, n=len(sheet.spec.families), misses=[miss], causes={cause: 1}, run="a" * 24,
                round=1, protected=room.digest(room.pins(sheet)))


def invoke(script, cwd, payload, *args):
    return subprocess.run([sys.executable, str(ROOT / f"scripts/classroom_{script}.py"), *args],
                          input=room.encode(payload), capture_output=True, cwd=cwd,
                          env=dict(os.environ, PYTHONPATH=str(ROOT / "src")))


@pytest.mark.parametrize("name", room.SOLVERS)
def test_installed_contract_through_gateway(monkeypatch, name):
    sheet = room.Worksheet(name)
    example = sheet.examples["1"]
    monkeypatch.setattr(sheet, "user", lambda _: example["user"])
    request, _ = sheet.request(sheet.role.instruction, {})
    monkeypatch.setenv("AEROFORGE_OLLAMA_URL", "http://fake.invalid/")
    responses = [json.dumps(example["answer"]), "bad JSON"]

    def fake(self, actual, profile, *, schema, timeout_s):
        assert self.base_url == "http://fake.invalid"
        assert actual.trace.attempt == 1 and not actual.tools
        assert actual.messages == request["messages"] and schema == request["schema"]
        assert actual.response_schema == sheet.role.output_schema
        assert actual.model_profile == profile.profile == request["profile"]
        assert actual.budget == sheet.role.model_budget and 0 < timeout_s <= actual.budget.deadline_s
        return ModelResponse(responses.pop(0), None, [], ModelUsage(), 1, profile.revision)

    monkeypatch.setattr(model.OllamaProvider, "call", fake)
    assert model.answer(request) == example["answer"]
    with pytest.raises(InvalidStructuredOutput):
        model.answer(request)
    assert not responses
    teacher.check_pack(lesson(name))


def test_model_rejects_modified_contract_before_provider(tmp_path, monkeypatch):
    def forbidden(*args):
        pytest.fail("unexpected provider")

    monkeypatch.setattr(model, "OllamaProvider", forbidden)
    sheet = room.Worksheet("prearm")
    request, _ = sheet.request("Review", dict(goal="Review", input={}))
    for changes in [dict(profile="other"), dict(budget={}), dict(schema={}), dict(task_id=5),
                    dict(messages=[*request["messages"], {}]), dict(messages=[{"role": "user"}, {}])]:
        with pytest.raises(ValueError):
            model.answer(request | changes)
    result = invoke("model", tmp_path, request | {"profile": "other"})
    assert result.returncode and result.stderr and not result.stdout


def test_teacher_pipes_exact_pack_and_only_one_reply(tmp_path):
    pack = lesson()
    saved = tmp_path / "seen.json"
    code = f"""
import json, sys
from pathlib import Path
data = sys.stdin.buffer.read()
Path({str(saved)!r}).write_bytes(data)
print('diagnostic', file=sys.stderr)
current = json.loads(data)['current']
print(json.dumps(dict(current, worksheet='Read carefully.', change='Clarify.')))
"""
    cmd = shlex.join([sys.executable, "-c", code])
    result = invoke("teacher", tmp_path, pack, "--command", cmd)
    assert result.returncode == 0 and b"diagnostic" in result.stderr
    assert saved.read_bytes() == room.encode(pack) + b"\n"
    assert json.loads(result.stdout) == dict(pack["current"], worksheet="Read carefully.", change="Clarify.")
    saved.unlink()
    result = invoke("teacher", tmp_path, pack | {"seeds": []}, "--command", cmd)
    assert result.returncode and result.stderr and not result.stdout and not saved.exists()


def test_reject_untrusted_nested_data_before_teacher(monkeypatch):
    monkeypatch.setattr(teacher.subprocess, "run", lambda *a, **kw: pytest.fail("pack escaped"))
    pack = lesson()
    for path, value in [
        (("task",), "other"), (("run",), "abc"), (("n",), True), (("protected",), "0" * 64),
        (("current", "rows"), []), (("current", "cues", "seeds"), "data"),
        (("examples", "1", "answer", "reference"), {}), (("causes", "unknown"), 1),
        (("methods",), dict(source="docs/methods/prearm.md", text="injected")),
        (("misses", 0, "input"), {}), (("misses", 0, "wrong"), dict(reference={})),
        (("misses", 0, "errors"), ["unrelated data"]),
        (("misses", 0, "errors"), [{"task_id": "abc"}]), (("misses", 0, "line"), 0),
    ]:
        changed = deepcopy(pack)
        target = changed
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        with pytest.raises(ValueError):
            teacher.teach(changed, "forbidden")
    with pytest.raises(ValueError, match="Duplicate"):
        decode(b'{"skill":"x","skill":"prearm"}')


@pytest.mark.parametrize("code", ["print('not JSON')", "print('{}')", "raise SystemExit(2)"])
def test_teacher_errors_have_no_stdout(tmp_path, code):
    cmd = shlex.join([sys.executable, "-c", code])
    result = invoke("teacher", tmp_path, lesson(), "--command", cmd)
    assert result.returncode and result.stderr and not result.stdout


def test_real_pack_shape_with_methods_and_later_incumbent(tmp_path, monkeypatch):
    monkeypatch.setattr(room, "DOCS", tmp_path)
    methods = tmp_path / "methods/prearm.md"
    methods.parent.mkdir()
    methods.write_text("Check thresholds.")
    sheet = room.Worksheet("prearm")
    rows = list(sheet.spec.generate("dev", 876, 1))
    current = dict(sheet.base, cues={"wish": "Request "})
    answers = [sheet.solve(row, current) for row in rows]
    answers[0]["actions"].append("EXTRA")
    answers[1]["sheet"]["wish"] = "wrong"
    answers[1]["actions"].append("EXTRA")
    notes = dict(source="docs/methods/prearm.md", text=methods.read_text())
    pack = sheet.pack(rows, answers, current, notes)
    pack.update(run="f" * 24, round=2, protected=room.digest(room.pins(sheet)))
    assert pack["causes"] == {"answer.actions": 1, "wish": 1}
    teacher.check_pack(decode(room.encode(pack)))
    with pytest.raises(ValueError):
        teacher.check_pack(pack | {"round": 1})
    with pytest.raises(ValueError):
        teacher.check_pack(pack | {"n": len(rows) - 1})
    pack["misses"][0]["wrong"].append({"input": "hidden"})
    with pytest.raises(ValueError):
        teacher.check_pack(pack)


@pytest.mark.parametrize("data", [b'[]', b'{} {}', b'{"n":NaN}', b'{"n":1e999}', b'{"a":{"n":1,"n":2}}'])
def test_require_one_strict_json_object(data):
    with pytest.raises(ValueError):
        decode(data)
