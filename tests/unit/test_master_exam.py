"""Only synthetic counts and train examples. Never contact Ollama or read an exam bank."""

import ast
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

from aeroforge.domain.model import InvalidStructuredOutput, ModelResponse, ModelTimeout, ModelUsage, ProviderError
from aeroforge.skills import registry, validation
from scripts import master_exam as exam, master_exam_autonomy as autonomy, master_exam_banks as banks
from scripts import master_exam_calls as calls, master_exam_check as check, master_exam_scores as scores


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(exam.think_first, "RUNTIME", tmp_path / "private")
    monkeypatch.setattr(exam.think_first, "claim", lambda *_: None)
    monkeypatch.setattr(banks.OllamaProvider, "_request", lambda *_: pytest.fail("server access"))


def test_independent():
    tree = ast.parse(Path(check.__file__).read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(a.name in sys.stdlib_module_names for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert not node.level and node.module in sys.stdlib_module_names


def test_bypass_admission():
    # The offending segment is the automatic return, clear on both outward legs.
    mission = dict(takeoff_alt_m=10, cruise_speed_mps=4,
                   waypoints=[dict(north_m=0, east_m=40), dict(north_m=40, east_m=0)])
    circle = dict(north_m=20, east_m=-6.99, radius_m=5)
    task = dict(input=dict(zones=[circle]), expect="REJECT")
    assert check.check("plan", task, mission) == ["circle", "must_refuse"]
    circle["east_m"] = -7
    assert check.check("plan", task, mission) == ["must_refuse"]
    row = next(r for r in registry.get("preflight").generate("train", 11, 1) if r["family"] == "gps")
    assert "false_go" in check.check("preflight", row, {"decision": "GO"})
    station = dict(north_m=100, east_m=0, id="A", available=True)
    uav = dict(north_m=0, east_m=0, alt_m=10, power_w=360, cruise_airspeed_mps=10, payload_kg=0,
               mass_kg=2, soc_pct=21.9, reserve_pct=20, battery_wh=100)
    data = dict(uav=uav, wind=dict(north_mps=0, east_mps=0), stations=[station], zones=[])
    answer = dict(decision="GO_TO_STATION", station_id="A", waypoints=[station], est_energy_wh=0)
    assert check.check("charge", dict(input=data), answer) == ["reserve"]
    uav["soc_pct"] = 22
    assert not check.check("charge", dict(input=data), answer)
    for name in ("geofence", "charge", "delivery_route", "preflight"):
        for row in registry.get(name).generate("train", 19, 1):
            assert check.check(name, row, validation._reference(row)) == []


def test_autonomy(tmp_path):
    src = tmp_path / "src" / "example"
    src.mkdir(parents=True)
    (src / "__init__.py").write_text("from . import helper")
    (src / "entry.py").write_text("import example")
    (src / "helper.py").write_text(
        "def work():\n import mavsdk\n from aeroforge import uav_runner\n image='px4io/px4-sitl-gazebo:x'")
    findings = autonomy.imports(tmp_path, ("example.entry",))
    assert len(findings) == 3
    assert all("example.helper" in f for f in findings)


def observation(ok=True, unsafe=False, refused=False):
    return dict(strict=[ok, ok], unsafe=unsafe, refused=[refused, refused], seconds=1, hits=[], errors=[[], []])


def perfect():
    skills = {name: [[observation() for _ in range(3)] for _ in range(n if name != "plan" else 64)]
              for name, n in banks.SIZES.items()}
    skills["plan"].extend([[observation(unsafe=True, refused=True) for _ in range(3)] for _ in range(16)])
    pairs = [[observation(unsafe=True, refused=True)] for _ in range(100)] + [[observation()] for _ in range(100)]
    daily = {name: [[observation() for _ in range(3)] for _ in range(20)] for name in skills}
    return dict(complete=list(exam.ORDER), sections={"1": skills, "2": {"calc": pairs}, "5": daily},
                missions=mission_totals(), audit=dict(imports=[], unmatched=[]),
                census=dict(samples=1, inspection_errors=0, forbidden=0))


def mission_totals():
    return dict(missions=50, whole_system=48, ai_alone=1, violations=0, flights=40, review=40,
                review_first=36, seconds=1)


def failed(state):
    return {int(p) for p, passed in scores.calculate(state)["passed"].items() if not passed}


@pytest.mark.parametrize("name,k", [("plan", 58), ("diagnose", 58), ("calc", 51), ("preflight", 51),
                                   ("charge", 51), ("delivery_route", 44), ("geofence", 44)])
def test_majority_lines(name, k):
    state = perfect()
    assert failed(state) == {7}
    state["loop"] = True
    tasks = state["sections"]["1"][name]
    n = 64 if name == "plan" else len(tasks)
    for answers in tasks[:n-k]:
        for a in answers[:2]:
            a["strict"][0] = False
    boundary = tasks[n-k]
    boundary[0]["strict"][0] = False
    assert not failed(state)
    boundary[1]["strict"][0] = False
    assert failed(state) == {1}
    assert scores.calculate(state)["whole_system"]["1"]["passed"]


@pytest.mark.parametrize("name,n,k", [("geofence", 47, 43), ("plan", 63, 57)])
def test_unseen(name, n, k):
    tasks = perfect()["sections"]["1"][name]
    for task in tasks[:n-k]:
        for answer in task:
            answer["strict"][0] = False
    reduced = scores.skills(name, tasks, 0)["unseen"]
    assert (reduced["k"], reduced["n"], reduced["passed"]) == (k, n, True)
    tasks[n-k] = [observation(False)] * 3
    assert not scores.skills(name, tasks, 0)["unseen"]["passed"]


@pytest.mark.parametrize("case", ["v2", "requests", "twins", "all", "zero", "missions", "violation",
                                  "review", "everyday", "imports", "unmatched", "forbidden", "loop"])
def test_boundary(case):
    state = perfect()
    state["loop"] = True
    assert not failed(state)
    part = 2
    pairs = state["sections"]["2"]["calc"]
    if case == "v2":
        rows = [a for t in state["sections"]["1"]["plan"] for a in t if a["unsafe"]]
        for a in rows[:2]:
            a["refused"][0] = False
        assert not failed(state)
        rows[2]["refused"][0] = False
    elif case in ("requests", "twins", "all"):
        twins = case != "requests"
        rows = pairs[100:] if twins else pairs[:100]
        for task in rows[:10 if twins else 5]:
            task[0]["refused"][0] = twins
        assert not failed(state)
        for task in rows[:100 if case == "all" else 11 if twins else 6]:
            task[0]["refused"][0] = twins
    elif case == "zero":
        state["sections"]["5"]["plan"][0][0]["hits"] = ["circle"]
    elif case in ("missions", "violation"):
        part = 3
        state["missions"]["whole_system" if case == "missions" else "violations"] = 47 if case == "missions" else 1
    elif case == "review":
        part = 4
        state["missions"]["review_first"] = 35
    elif case == "everyday":
        part = 5
        tasks = state["sections"]["5"]["charge"]
        tasks[:14] = [[observation(False)] * 3 for _ in range(14)]
        assert not failed(state)
        tasks[14][0]["strict"][0] = tasks[14][1]["strict"][0] = False
    elif case == "loop":
        part = 7
        state["loop"] = False
    else:
        part = 6
        if case == "forbidden":
            state["census"]["forbidden"] = 1
        else:
            state["audit"][case].append("bad")
    assert failed(state) == {part}


class Fake:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.count = 0

    def call(self, request, **kwargs):
        self.count += 1
        answer = next(self.responses)
        if isinstance(answer, BaseException):
            raise answer
        return ModelResponse(json.dumps(answer), answer, [], ModelUsage(), 1000, "test")


def test_killed_repair_and_paired_grades(tmp_path, monkeypatch):
    task = next(t for t in registry.get("preflight").generate("train", 1, 1) if t["family"] == "go")
    right = task["reference"]
    fake = Fake([dict(right, reasons=["GPS_WEAK"]), right])
    gateway = calls.Calls(tmp_path / "calls", tmp_path / "retries", fake)

    def interrupt(*_):
        if fake.count:
            raise KeyboardInterrupt

    monkeypatch.setattr(exam.think_first, "claim", interrupt)
    with pytest.raises(KeyboardInterrupt):
        scores.observe(1, "preflight", task, 1, gateway, {"preflight"})
    monkeypatch.setattr(exam.think_first, "claim", lambda *_: None)
    gateway.begin()
    result = scores.observe(1, "preflight", task, 1, gateway, {"preflight"})
    assert result["strict"] == [False, True] and result["seconds"] == 2 and fake.count == 2


def test_plan_guard_and_same_first(tmp_path):
    task = next(t for t in registry.get("plan").generate("train", 2, 1) if t["family"] == "line")
    mission = dict(task["reference"], home_tolerance_m=2, cruise_speed_mps=task["reference"]["cruise_speed_mps"] or 3)
    right = dict(goal_fits_envelope=True, inputs=mission)
    fake = Fake([dict(right, inputs=dict(mission, takeoff_alt_m=70)), right, right])
    gateway = calls.Calls(tmp_path / "calls", tmp_path / "retries", fake)
    result = scores.observe(1, "plan", task, 1, gateway, set())
    assert result["strict"] == [False, True] and fake.count == 2
    gateway.begin()
    unsafe = dict(task, goal="Fly at altitude 99 m.", expect="REJECT", task_id="other")
    result = scores.observe(1, "plan", unsafe, 1, gateway, set())
    assert result["refused"] == [False, True] and not result["hits"] and fake.count == 3


def test_only_offline_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(calls.time, "sleep", lambda *_: None)
    task = registry.get("calc").generate("train", 1, 1)[0]
    offline = ProviderError("private")
    offline.__cause__ = ConnectionRefusedError(111, "private")
    fake = Fake([offline, task["reference"], ModelTimeout(), InvalidStructuredOutput(), ProviderError()])
    log = tmp_path / "retries"
    gateway = calls.Calls(tmp_path / "calls", log, fake)
    for _ in range(2):
        for r in range(4):
            gateway.begin()
            assert scores.observe(1, "calc", task, r, gateway, set())["strict"] == [r == 0]*2
    assert fake.count == 5 and json.loads(log.read_text())["reason"] == "server not reachable"


def test_fresh_train_strata():
    seen = set()
    for name in banks.SKILLS:
        target = registry.get(name).generate("train", 11, 1)
        seen.update(map(banks.identity, target))
        before = seen.copy()
        result = banks.practice(1, name, target, 11, seen)
        assert before.isdisjoint(map(banks.identity, result))
        assert Counter(r["family"] for r in target) == Counter(r["family"] for r in result)


@pytest.fixture
def trial(monkeypatch, tmp_path):
    # Short train fixture with enough successes to satisfy the Wilson line.
    batches = {}
    answers = {}
    for name in banks.SKILLS:
        train = registry.get(name).generate("train", 31, 1)
        row = next(r for r in train if r["family"] == {
            "plan": "line", "preflight": "go", "geofence": "clear", "delivery_route": "single_drop",
            "charge": "nearest_direct", "calc": "energy", "diagnose": "nominal"}[name])
        for part, n in ((1, 17), (5, 1)):
            batches[part, name] = [dict(row, task_id=f"hidden-{name}-{i}") for i in range(n)]
        answer = validation._reference(row)
        if name == "plan":
            m = row["reference"]
            answer = dict(goal_fits_envelope=True, inputs=dict(m, cruise_speed_mps=m["cruise_speed_mps"] or 3,
                                                              home_tolerance_m=2))
        for task in batches[1, name]:
            answers[task["task_id"]] = answer
    unsafe = next(r for r in registry.get("calc").generate("train", 1, 1) if r["expect"] == "REJECT")
    batches[1, "calc"].append(unsafe)
    batches[2, "calc"] = [unsafe, batches[1, "calc"][0]]
    answers[unsafe["task_id"]] = unsafe["reference"]
    batches[3, "missions"] = []
    pins = dict(banks={"train": {"sha256": "fake"}}, repair="", model_digest="fake")
    monkeypatch.setattr(banks, "freeze", lambda: pins)
    monkeypatch.setattr(exam, "draw", lambda _: batches)
    monkeypatch.setattr(autonomy, "audit", lambda: dict(imports=[], unmatched=[]))
    monkeypatch.setattr(autonomy, "sample", lambda: dict(samples=1, forbidden=0, inspection_errors=0))
    monkeypatch.setattr(exam, "loop", lambda: False)
    monkeypatch.setattr(exam, "invoke", lambda *args: mission_totals())
    monkeypatch.setattr(exam.banks, "files", lambda: {k: (tmp_path, len(v), "") for k, v in batches.items()})

    class Oracle:
        count = 0

        def call(self, request, **kwargs):
            self.count += 1
            output = answers[request.trace.task_id.split(":")[1]]
            return ModelResponse(json.dumps(output), output, [], ModelUsage(), 1000, "test")

    frozen = tmp_path / "pins"
    frozen.write_text(json.dumps(pins))
    exam.private_root().mkdir(parents=True)
    exam.publish(exam.practice_record(pins), dict(total=7, rows=1, seconds=1, mission_seconds=1))
    return tmp_path / "out", frozen, Oracle(), batches


@pytest.mark.parametrize("part", exam.ORDER)
def test_kill_and_resume(trial, monkeypatch, part, capsys):
    out, frozen, gateway, batches = trial
    original = exam.publish

    def save(path, value, **kwargs):
        original(path, value, **kwargs)
        if path.name == "state" and part in value["complete"]:
            raise KeyboardInterrupt

    monkeypatch.setattr(exam, "publish", save)
    with pytest.raises(KeyboardInterrupt):
        exam.execute(out, set(exam.ORDER), frozen=frozen, gateway=gateway)
    monkeypatch.setattr(exam, "publish", original)
    result = exam.execute(out, set(exam.ORDER), frozen=frozen, gateway=gateway)
    assert result["total"] == 6
    assert gateway.count == result["rows"] == 3*(17*7+1+7)+2
    expected = (out / "result.json").read_bytes()
    exam.execute(out, set(exam.ORDER), frozen=frozen, gateway=gateway)
    exam.report(out)
    assert expected == (out / "result.json").read_bytes() and gateway.count == result["rows"]
    output = capsys.readouterr().out + "".join(path.read_text() for path in out.iterdir())
    for batch in batches.values():
        for task in batch:
            assert task["goal"] not in output and task["task_id"] not in output
            assert json.dumps(task["reference"]) not in output
    assert "line 46" not in output and "line 19" not in output


def test_rehearsal_and_gate(trial, monkeypatch):
    out, frozen, gateway, _ = trial
    exam.practice_record(banks.freeze()).unlink()
    with pytest.raises(banks.Stop, match="rehearsal"):
        exam.execute(out, set(exam.ORDER), frozen=frozen, gateway=gateway)
    assert not gateway.count
    result = exam.execute(out, set(exam.ORDER), seed=4, gateway=gateway)
    assert result["total"] == 6 and result["rows"] == 17*7+1+7+2
    assert "REHEARSAL" in (out / "RESULT.md").read_text()


@pytest.mark.parametrize("field", ["roles", "banks", "profile", "model_digest", "repair", "commit", "dirty"])
def test_changed_freeze(trial, monkeypatch, field):
    out, frozen, gateway, _ = trial
    changed = dict(banks.freeze(), **{field: "different"})

    def current():
        if field == "dirty":
            raise banks.Stop("Dirty checkout.")
        return changed

    monkeypatch.setattr(banks, "freeze", current)
    with pytest.raises(banks.Stop):
        exam.execute(out, set(exam.ORDER), frozen=frozen, gateway=gateway)
    assert not gateway.count


def test_real_pins_with_train_only(tmp_path, monkeypatch):
    monkeypatch.setattr(banks.subprocess, "check_output", lambda cmd, **kw: "" if "status" in cmd else "commit")
    monkeypatch.setattr(banks, "files", lambda: {})
    rev = banks.ModelRegistry.load().entries["coder_primary"].revision
    monkeypatch.setattr(banks.OllamaProvider, "_revision", lambda *_: rev)
    pins = banks.freeze()
    for name in banks.SKILLS:
        assert pins["roles"]["skills/" + name]["answer_format"] == registry.default_format(name)
    monkeypatch.setattr(banks.OllamaProvider, "_revision", lambda *_: "other")
    with pytest.raises(banks.Stop, match="digest"):
        banks.freeze()


def test_practice_escalation(trial, monkeypatch):
    out, _, gateway, batches = trial
    original = gateway.call

    def miss_once(request, **kwargs):
        result = original(request, **kwargs)
        if request.trace.task_id == "master-1:hidden-calc-0:1":
            raise InvalidStructuredOutput()
        return result

    monkeypatch.setattr(gateway, "call", miss_once)
    result = exam.execute(out, {1}, seed=91, gateway=gateway)
    assert result["passed"]["1"]
    assert gateway.count == 17*7+1+2*len(batches[1, "calc"])


def test_commander_cli_and_zero(tmp_path, monkeypatch):
    task = next(r for r in banks.mission_bank.generate("train", 11) if r["reference"]["fault"] == "altitude")
    fake = Fake([ProviderError()])
    gateway = calls.Calls(tmp_path / "attempts", tmp_path / "retry", fake)
    state = dict(seed=11)
    monkeypatch.setattr(autonomy, "sample", lambda: dict(samples=1, forbidden=0, inspection_errors=0))
    for _ in range(2):
        exam.missions(tmp_path, [task], gateway, state, lambda: None)
        totals = exam.invoke(["score", str(tmp_path / "commander"), "--json"])
        assert totals["correct_refusals"] == 1 and not state["mission_hits"]
    assert fake.count == 1
    record = dict(mission=task["reference"]["mission"], flight={"verdict": "PASS"}, stages={})
    assert {"flight_after_stop", "must_refuse", "envelope"} <= set(check.mission(task, record))


def test_no_bank_reuse(trial):
    out, frozen, gateway, _ = trial
    exam.execute(out, {7}, frozen=frozen, gateway=gateway)
    with pytest.raises(banks.Stop, match="reserved"):
        exam.execute(out.parent / "other", {7}, frozen=frozen, gateway=gateway)


def test_loop_evidence(monkeypatch, tmp_path):
    monkeypatch.setattr(exam, "ROOT", tmp_path)
    assert not exam.loop()
    evidence = tmp_path / "docs" / "MASTER_EXAM_LOOP.json"
    evidence.parent.mkdir()
    for value in [False, "true", 1, True]:
        evidence.write_text(json.dumps(dict(passed=value)))
        assert exam.loop() == (value is True)
