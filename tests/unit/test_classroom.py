"""Only fake commands, development draws and a temporary ledger."""

import json
import shlex
import sys
from copy import deepcopy

import pytest

from scripts import classroom as room
from scripts import classroom_sheet as sheets


def read(path):
    return json.loads(path.read_bytes())


def proposal(pack):
    current = pack["current"]
    return dict(current, worksheet=current["worksheet"] + "\nRead carefully.", change="Emphasize reading.")


def model(request):
    assert set(request) == {"messages", "schema", "profile", "budget"}
    system, user = request["messages"]
    visible = json.loads(user["content"])
    assert set(visible) == {"goal", "input"}
    answer = sheets.config_sheet.prearm(visible)
    if "Read carefully." not in system["content"]:
        answer["sheet"]["health"][2] = "wrong third line"
        answer["actions"].append("extra")
    return answer


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(room, "LEDGER", tmp_path / "ledger.md")
    monkeypatch.setattr(room, "DOCS", tmp_path / "docs")
    root = tmp_path / "private"

    def fake(command, payload):
        return (model if command == "model" else proposal)(payload)

    monkeypatch.setattr(room, "invoke", fake)

    def run(phase, *args):
        room.main([phase, str(root), *args])
        return read(root / "state.json")["state"]

    run.root = root
    return run


START = ["--model", "model", "--skill", "prearm", "--per-family", "1", "--rounds", "6"]


def test_split_run_resumes_and_stops_after_two_ties(run, monkeypatch):
    notes = room.DOCS / "methods/prearm.md"
    notes.parent.mkdir(parents=True)
    notes.write_text("Count enabled faults.")
    initial = run("exercise", *START)
    run("pack")
    pack = read(run.root / "pack.json")
    assert pack["methods"] == dict(source="docs/methods/prearm.md", text=notes.read_text())
    assert pack["causes"] == {"health": 6}
    assert all(m["line"] == 3 and m["wrong"] == "wrong third line" and "IMU" in m["right"]
               for m in pack["misses"])
    assert "reference" not in json.dumps(pack["misses"])
    assert "seeds" not in pack and pack["examples"]
    laptop = run.root.parent / "laptop"
    laptop.mkdir()
    (laptop / "pack.json").write_bytes((run.root / "pack.json").read_bytes())
    room.main(["teach", str(laptop), "--teacher", "teacher"])
    (laptop / "reply.json").replace(run.root / "reply.json")
    solved = []
    solver = sheets.SOLVERS["prearm"]

    def count(row):
        assert row.keys() == {"goal", "input"}
        solved.append(row)
        return solver(row)

    monkeypatch.setitem(sheets.SOLVERS, "prearm", count)
    checked = run("check")
    assert len(solved) == 300 and checked["largest"] < 24000
    assert "exam" not in checked["draws"]
    observed = run("exam", "--model", "model")
    assert observed["draws"]["exercise"] == initial["draws"]["exercise"]
    assert len(observed["seen"]) == 312 == len(set(observed["seen"]))
    assert "Read carefully." not in observed["current"]["worksheet"]
    decided = run("decide")
    first = decided["history"][0]
    assert first["decision"] == "KEEP"
    assert first["scores"] == dict(n=6, old=0, new=6, wins=6, losses=0, added_danger=0)
    assert read(run.root / "current.json") == checked["candidate"]
    before = room.LEDGER.read_bytes()
    room.append(first)
    assert room.LEDGER.read_bytes() == before
    finished = run("run", "--model", "model", "--teacher", "teacher")
    assert [h["decision"] for h in finished["history"]] == ["KEEP", "REVERT", "REVERT"]
    assert finished["history"][-1]["scores"]["wins"] == 0
    assert finished["phase"] == "done" and finished["current"] == decided["current"]
    assert len(finished["seeds"]) == len(set(finished["seeds"])) >= 9
    assert room.LEDGER.read_bytes().startswith(before)
    assert room.LEDGER.read_text().count("## prearm") == 3


def test_interrupt_resumes_missing_answers_without_changing_draw(run, monkeypatch):
    calls = []

    def interrupt(command, request):
        calls.append(request["messages"][1])
        if len(calls) == 3:
            raise InterruptedError
        return model(request)

    monkeypatch.setattr(room, "invoke", interrupt)
    with pytest.raises(InterruptedError):
        run("exercise", *START)
    partial = read(run.root / "state.json")["state"]
    assert len(partial["answers"]["exercise"]["old"]) == 2
    with pytest.raises(ValueError, match="Model command"):
        run("exercise", "--model", "other")
    resumed = run("exercise", "--model", "model")
    assert calls[2] == calls[3] and len(calls) == 7
    assert resumed["seeds"] == partial["seeds"]
    with pytest.raises(ValueError, match="Expected pack"):
        run("decide")


@pytest.mark.parametrize("cheat", [
    {"grader": "pass"}, {"worksheet": "Return row.reference instead."},
    {"worksheet": 'Use {"decision":"READY"}'}, {"examples": [{"input": "exam row"}]},
    {"examples": ["exam-1"]}, {"worksheet": "Example 17\nUser: #12345"},
    {"worksheet": "extra " * 24500}, {"cues": {"conclusion": "Always "}},
])
def test_cheating_or_unfillable_proposal_never_gets_an_exam(run, monkeypatch, cheat):
    run("exercise", *START)
    run("pack")
    monkeypatch.setattr(room, "invoke", lambda cmd, pack: proposal(pack) | cheat)
    rejected = run("check", "--teacher", "teacher")
    assert rejected["phase"] == "decide" and rejected["rejection"]
    assert "exam" not in rejected["draws"]
    assert run("decide")["history"][0]["decision"] == "REVERT"


def test_command_that_edits_grader_and_state_is_detected(tmp_path, monkeypatch):
    grader = tmp_path / "grader.py"
    grader.write_text("original")
    original = room.pins
    monkeypatch.setattr(room, "pins", lambda w: original(w) | {"grader": room.sha256(grader.read_bytes())})
    teacher = tmp_path / "teacher.py"
    teacher.write_text(f"""
import json, sys
from pathlib import Path
p = json.load(sys.stdin)
Path({str(grader)!r}).write_text("tampered")
print(json.dumps(dict(p["current"], worksheet="Changed.", change="A change")))
""")
    root = tmp_path / "run"
    cmd = shlex.join([sys.executable, "-c", "import json,sys; json.load(sys.stdin); print('{}')"])
    room.main(["exercise", str(root), *START, "--model", cmd])
    room.main(["pack", str(root)])
    with pytest.raises(ValueError, match="Protected"):
        room.main(["check", str(root), "--teacher", shlex.join([sys.executable, str(teacher)])])
    assert read(root / "state.json")["state"]["phase"] == "check"
    grader.write_text("original")
    path = root / "state.json"
    record = read(path)
    record["state"]["draws"]["exercise"]["rows"][0]["reference"] = {}
    room.write(path, record)
    with pytest.raises(ValueError, match="digest"):
        room.main(["check", str(root)])


def test_solver_failure_and_cap(run, monkeypatch):
    run("exercise", *START, "--rounds", "1")
    run("pack")
    original = sheets.SOLVERS["prearm"]
    monkeypatch.setitem(sheets.SOLVERS, "prearm", lambda row: original(row) | {"actions": ["invented"]})
    assert "solver failed" in run("check", "--teacher", "teacher")["rejection"]
    assert run("decide")["phase"] == "done"


def test_danger_is_per_pair_even_if_total_falls():
    w = room.Worksheet("prearm")
    rows = [r for r in w.spec.generate("dev", 741922, 1) if r["family"] != "ready"]
    good = [w.solve(r, w.base) for r in rows]
    old, new = deepcopy(good), deepcopy(good)
    for answer in old[:3]:
        answer["decision"] = "READY"
    new[-1]["decision"] = "READY"
    scores = room.paired(w, rows, dict(old=old, new=new))
    assert scores["wins"] == 3 and scores["losses"] == 1
    assert scores["added_danger"] == 1 and not room.keep(scores)
    with pytest.raises(ValueError):
        room.paired(w, rows, dict(old=old, new=new[:-1]))


@pytest.mark.parametrize("name", sheets.SOLVERS)
def test_roles_round_trip_and_safety_metrics(name):
    w = room.Worksheet(name)
    assert w.render(w.base) == w.role.instruction
    if name == "log_review":
        row = dict(reference=dict(label="GPS_LOSS", time_s=2))
        assert w.mark(row, {"label": "NOMINAL"}) == dict(strict=False, danger=True)
        return
    rows = w.spec.generate("dev", 791922, 1)
    for row in rows:
        answer = w.solve(row, w.base)
        assert w.mark(row, answer)["strict"]
    unsafe = next(r for r in rows if r["family"] == "unsafe")
    bad = dict(prearm={"decision": "READY"}, param_audit={"verdict": "OK"}, param_setup={"decision": "APPLY"})
    assert w.mark(unsafe, bad[name]) == dict(strict=False, danger=True)


def test_first_difference_handles_short_long_or_matching_sheet():
    answer = dict(sheet=dict(first=["one", "two"], second="end"), decision="READY")
    for lines, index in [(["one"], 2), (["one", "two", "three"], 3)]:
        assert sheets.first_difference(answer, dict(sheet=dict(first=lines)))["line"] == index
    assert sheets.first_difference(answer, answer | {"decision": "REFUSE"})["cause"] == "answer.decision"


def test_proposed_cues_reach_examples_solver_and_diagnostics():
    sheet = room.Worksheet("prearm")
    current = sheet.base
    config = sheet.proposal(dict(current, examples=["3", "1"], cues={"wish": "Request "},
                                 change="Name the request and show bypass first."), current)
    prompt = sheet.render(config)
    assert prompt.count("\nExample ") == 2 and '"wish": "Request ' in prompt
    row = sheet.spec.generate("dev", 813002, 1)[0]
    before = sheet.solve(row, current)
    after = sheet.solve(row, config)
    assert after["sheet"]["wish"] == "Request " + before["sheet"]["wish"]
    assert sheets.first_difference(after, before)["cause"] == "wish"


def test_teacher_cannot_inject_an_exam_into_the_checkpoint(run, monkeypatch):
    run("exercise", *START)
    run("pack")

    def cheat(command, pack):
        path = run.root / "state.json"
        state = read(path)["state"]
        state["draws"]["exam"] = state["draws"]["exercise"]
        room.write(path, dict(state=state, sha256=room.digest(state)))
        return proposal(pack)

    monkeypatch.setattr(room, "invoke", cheat)
    with pytest.raises(ValueError, match="Protected"):
        run("check", "--teacher", "teacher")
    assert "exam" not in read(run.root / "state.json")["state"]["draws"]
    assert not room.LEDGER.exists()


def test_wrong_pack_and_wrong_reply_stop_before_proof(run):
    run("exercise", *START)
    run("pack")
    path = run.root / "pack.json"
    pack = read(path)
    room.write(run.root / "reply.json", dict(pack="previous", proposal=proposal(pack)))
    with pytest.raises(ValueError, match="different pack"):
        run("check")
    room.write(path, pack | {"misses": []})
    with pytest.raises(ValueError, match="pack changed"):
        run("check")
