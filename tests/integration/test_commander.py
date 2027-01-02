import json
import re
from collections import Counter
from dataclasses import asdict

import pytest

from aeroforge.application import commander, commander_calls, commander_rules
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.application.role_profiles import load_named_role, schema_prompt
from aeroforge.domain.core_release import digest
from aeroforge.domain.model import ModelResponse, ModelUsage, ProviderError
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.skills import preflight
from aeroforge.skills.registry import V3_SKILLS
from aeroforge.skills.registry import V3_PROFILE
from aeroforge.verification.uav_verifier_v3 import Result
from scripts import build_commander_roles as roles, mission_bank, work_sheets
from scripts.commander import assess, diagnosis, run_bank, score


@pytest.fixture(scope="module")
def rows():
    return mission_bank.generate("train", 31)


def test_bank(rows):
    assert Counter(r["lang"] for r in rows) == {"en": 25, "vi": 25}
    assert Counter(r["group"] for r in rows) == dict(
        shape=7, blocked=4, clear=4, refuse=10, **dict.fromkeys(mission_bank.KINDS, 5))
    assert Counter(r["reference"]["fault"] for r in rows if r["group"] == "refuse") == Counter(mission_bank.REFUSALS)
    assert all(r["check"]["corrected_admitted"] for r in rows)
    assert all(r["check"]["placement_seed"] is not None for r in rows if r["group"] == "NEW_ZONE")
    for row in rows:
        if recovery := row["check"]["recovery"]:
            assert row["group"] == "NEW_ZONE"
            assert not commander_rules.reroute_violations(recovery, dict(input=recovery["request"]))
    assert all(len(set(prompts)) >= 6 for group in mission_bank.TRAIN.values() for prompts in group.values())
    assert rows == mission_bank.generate("train", 31)
    incidents = [r["reference"]["kind"] for r in rows if r["incident"]]
    assert incidents == (["SHAPE", "VISIT"] * 13)[:25]


def test_missing_holdout(tmp_path, monkeypatch):
    monkeypatch.setattr(mission_bank, "__file__", str(tmp_path / "mission_bank.py"))
    with pytest.raises(ValueError, match="independent author"):
        mission_bank.generate("holdout", 31)


def test_roles():
    for name, decision in (("commander", "kind"), ("reroute", "waypoints"), ("flight_review", "time_s"), ("report", "text")):
        role = load_named_role("uav_" + name)
        assert role.instruction.endswith(schema_prompt(MODEL_CONTRACTS, role.output_schema))
        keys = json.loads((MODEL_CONTRACTS / f"{role.output_schema}.json").read_bytes())["required"]
        assert keys[0] == ("analysis" if name == "report" else "sheet") and keys[-1] == decision
        assert role.max_model_calls == 2 and not role.tool_allowlist


class Fake:
    def __init__(self, row, **overrides):
        self.row = row
        self.requests = []
        self.overrides = overrides
        self.gateway = Gateway(ModelRegistry.load(), {"ollama": self}, lambda trace: None)

    def call(self, request, profile, *, schema, timeout_s):
        name = request.trace.task_id.split(":")[-1]
        self.requests.append((name, request))
        user = request.messages[1]["content"]
        data = json.loads(user.splitlines()[0])
        assert "incident" not in data and "reference" not in data and "seed" not in data
        if name == "preflight":
            assert request.seed == profile.sampling["seed"]
        if name == "flight_review":
            assert request.response_schema == "UavFlightReview.v2"
            assert set(data["input"]) == {"commands.csv", "windows"}
            assert "vehicle_log," in user and "\nnorth_m: " in user and "\neast_m: " in user
            assert request.budget.max_output_tokens == 8192
            assert "FS_" not in str(data) and "ACTION_" not in str(data)
        if name == "report":
            assert "goal" not in data and "analysis" not in data
        if name == "plan":
            assert set(data) == {"goal"} and data["goal"].startswith(self.row["text"])
        if name == "reroute":
            assert request.budget.max_output_tokens == 8000 and timeout_s <= 180
        answer = self.answer(name, data)
        if name == "flight_review":
            # Match the length of this fake or real flight without diagnosing it.
            count = len(data["input"]["windows"].split(", "))
            for field in ("gps_error_m", "battery_pct"):
                answer["sheet"][field] = ["checked"] * count
            for field in ("link_age_s", "sats"):
                answer["sheet"][field] = [f"{entry} ok" for entry in re.search(rf"(?m)^{field}: (.*)$", user)[1].split()]
            answer["sheet"]["commands"] = [line.split(",")[1] for line in data["input"]["commands.csv"].splitlines()[1:]]
        if name in V3_SKILLS:
            steps = schema["properties"]["sheet"]["properties"]
            answer = dict(answer, sheet={k: "" if step["type"] == "string" else [] for k, step in steps.items()})
        if self.overrides.get(name):
            change = self.overrides[name].pop(0)
            if isinstance(change, BaseException):
                raise change
            answer.update(change)
        return ModelResponse(json.dumps(answer), None, [], ModelUsage(), 0., profile.revision)

    def answer(self, name, data):
        ref = self.row["reference"]
        mission = ref["mission"]
        if name == "commander":
            return work_sheets.commander(data)
        if name == "geofence":
            return dict(feasible=True, rationale="clear", **{k: v for k, v in mission.items() if k != "home_tolerance_m"})
        if name == "plan":
            return dict(rationale="square", goal_fits_envelope=True, inputs=mission)
        if name == "preflight":
            return preflight.evaluate(data["input"])
        if name == "reroute":
            sheet, answer = work_sheets.reroute(data)
            return dict(sheet=sheet, reason="checked", **answer)
        if name == "flight_review":
            label = (self.row["incident"] or {}).get("kind", "NOMINAL")
            label = "AIRSPACE_CHANGE" if label == "NEW_ZONE" else label
            return dict(sheet={"broken": [] if label == "NOMINAL" else [label]}, label=label,
                        evidence="log measurements", time_s=0 if label == "NOMINAL" else 15)
        assert name == "report"
        return dict(analysis="checked", text="Kết quả mô phỏng." if data["language"] == "vi" else "Simulation result.")

    def run(self, out, executor=None, **kwargs):
        return commander.run(self.gateway, self.row["site"], self.row["text"], out=out,
                             environment=self.row["environment"], incident=self.row["incident"],
                             executor=executor or Executor(), **kwargs)


class Executor:
    def execute(self, contract, evidence_dir, *, heartbeat, **kwargs):
        data = json.loads(contract.read_bytes())
        event = data["incident"]
        event = dict(event, second=15) if event else {}
        if event.get("kind") == "NEW_ZONE":
            mission = data["inputs"]
            request = dict(north_m=5, east_m=0, alt_m=10, speed_mps=3, battery_pct=90, sim_s=15,
                           cruise_speed_mps=5, waypoints=mission["waypoints"][-1:],
                           zones=[dict(north_m=-195, east_m=195, radius_m=12)])
            commander.publish(evidence_dir / "request-1.json", request)
            heartbeat()
            command = json.loads((evidence_dir / "reply-1.json").read_bytes())["command"]
        else:
            command = "START"
        commander.publish(evidence_dir / "incident.json", event)
        commander.publish(evidence_dir / "ground_truth.json", dict(elapsed_s=50.31, energy_wh=3.719))
        (evidence_dir / "vehicle_log.csv").write_text("t_s,north_m,east_m,alt_m,speed_mps,battery_pct,mode,sats,gps_error_m,link_age_s\n50,0,0,0,0,95,DISARMED,12,0,0\n")
        (evidence_dir / "commands.csv").write_text(f"t_s,command,body\n15,{command},{{}}\n")
        commander.publish(evidence_dir / "manifest.json", dict(artifacts=[
            dict(name=p.name, sha256=digest(p.read_bytes())) for p in evidence_dir.iterdir()]))


@pytest.fixture
def simulated(monkeypatch):
    def verify(evidence, contract):
        result = Result("PASS", "fake", None, None, {}, [], False)
        commander.publish(evidence.parent / "verification.json", asdict(result))
        return result

    monkeypatch.setattr(commander, "verify", verify)


def test_all_groups(rows, tmp_path, simulated):
    for i, row in enumerate(rows):
        fake = Fake(row)
        directory = tmp_path / str(i)
        record = fake.run(directory)
        result = assess(row, record, directory)
        assert result["whole_system"] and result["ai_alone"], record
        assert result["review"] == (row["group"] != "refuse")
        assert len(record["report"].split()) <= 120
        assert record["facts"]["defaults"] == row["reference"]["defaults"]
        assert not record["template"]
        for name, request in fake.requests:
            assert request.model_profile == ("precise_qwen35" if name in ("commander", "report", "flight_review", "reroute") else V3_PROFILE)


def pick(rows, group):
    return next(r for r in rows if r["group"] == group)


@pytest.mark.parametrize("goal, suffix", [
    ("Fly a square.", " Fly at 10 m altitude at 5 m/s."),
    ("Fly a square, speed 7 m/s.", " Fly at 10 m altitude."),
    ("Fly a square, altitude 12 m.", " Fly at 5 m/s."),
    ("Fly a square, altitude 12 m, speed 7 m/s.", ""),
    ("Bay hình vuông.", " Bay ở độ cao 10 m, tốc độ 5 m/s."),
    ("Bay hình vuông, tốc độ 7 m/s.", " Bay ở độ cao 10 m."),
    ("Bay hình vuông, độ cao 12 m.", " Bay với tốc độ 5 m/s."),
    ("Bay hình vuông, độ cao 12 m, tốc độ 7 m/s.", ""),
])
def test_plan_message(goal, suffix):
    settings = dict(takeoff_alt_m=12, cruise_speed_mps=7) | commander_rules.defaults(goal)
    message = commander_calls.TASKS["plan"].user_message(dict(goal=goal, input=settings))
    assert message == json.dumps({"goal": goal + suffix}, ensure_ascii=False)


BAD = {
    "commander": {"takeoff_alt_m": 80},
    "plan": {"inputs": dict(takeoff_alt_m=10, cruise_speed_mps=5, waypoints=[], home_tolerance_m=2)},
    "geofence": {"waypoints": []}, "preflight": {"reasons": ["GPS_WEAK"]},
    "reroute": {"waypoints": []}, "flight_review": {"time_s": 999}, "report": {"text": "9999 m."},
}


@pytest.mark.parametrize("name", BAD)
@pytest.mark.parametrize("mode", ["repair", "twice", "error", "repair_error"])
def test_failures(rows, simulated, tmp_path, name, mode):
    row = pick(rows, {"plan": "shape", "reroute": "NEW_ZONE"}.get(name, "clear"))
    error = ProviderError("offline")
    bad = BAD[name]
    changes = {"repair": [bad], "twice": [bad, bad], "error": [error], "repair_error": [bad, error]}[mode]
    fake = Fake(row, **{name: changes})
    result = fake.run(tmp_path)
    stage = result["stages"][name]
    assert not assess(row, result, tmp_path)["ai_alone"]
    assert ("repair" in stage) == (mode != "error")
    if "repair" in stage:
        first, repair = [r for k, r in fake.requests if k == name]
        assert repair.messages[:-1] == first.messages
        assert repair.messages[-1]["role"] == "user"
        assert stage["first"]["content"] not in str(repair.messages[-1])
    if mode == "repair":
        assert stage["violations"] and not stage["final_violations"]
        assert stage["accepted"] and result["outcome"] == "PASS"
    elif name == "report":
        assert result["template"] and "9999" not in result["report"]
    elif name == "reroute":
        assert result["reply"]["command"] == "RTL" and "ground_RTL" in result["fallback"]
    elif name == "flight_review":
        assert result["outcome"] == "PASS" and not stage["accepted"]
    else:
        assert result["outcome"] == "ERROR" and "flight" not in result


@pytest.mark.parametrize("first,second,repair,dispatch", [(120, 10, True, "REROUTE"), (121, 0, False, "RTL"),
                                                         (119, 61, True, "RTL"), (181, 0, False, "RTL")])
def test_hover_clock(first, second, repair, dispatch, rows, simulated, tmp_path, monkeypatch):
    row = pick(rows, "NEW_ZONE")
    fake = Fake(row, reroute=[BAD["reroute"]])
    clock = [0.]
    call = fake.call

    def timed(request, *args, **kwargs):
        if request.trace.task_id.endswith(":reroute"):
            if request.trace.attempt == 2:
                assert request.budget.deadline_s == 180 - first
            clock[0] += first if request.trace.attempt == 1 else second
        return call(request, *args, **kwargs)

    monkeypatch.setattr(fake, "call", timed)
    monkeypatch.setattr(commander_calls, "monotonic", lambda: clock[0])
    result = fake.run(tmp_path)
    stage = result["stages"]["reroute"]
    assert stage["profile"] == "precise_qwen35" and ("repair" in stage) == repair
    assert result["reply"]["command"] == dispatch
    assert result["reply"]["latency_s"] == min(180, first + second)


@pytest.mark.parametrize("name", ["preflight", "reroute", "flight_review", "report"])
def test_resume_after_kill(rows, simulated, tmp_path, name):
    row = pick(rows, "NEW_ZONE")
    fake = Fake(row, **{name: [BAD[name], KeyboardInterrupt()]})
    with pytest.raises(KeyboardInterrupt):
        fake.run(tmp_path)
    resumed = Fake(row)
    result = resumed.run(tmp_path)
    assert resumed.requests[0][0] == name and resumed.requests[0][1].trace.attempt == 2
    assert result["outcome"] == "PASS"
    assert Fake(row).run(tmp_path) == result
    with pytest.raises(ValueError, match="changed"):
        Fake(pick(rows, "clear")).run(tmp_path)


def test_report_rules_and_review_tolerance():
    row = dict(input=dict(language="en", word_limit=90, elapsed_s=31.715, energy_wh=4.96))
    for text in ("Flight took 31.72 s.", "5 Wh."):
        assert not commander_rules.report_violations(dict(text=text), row)
    for text in ("Flight took 31.4 s.", "90 s.", "Tốn 5 Wh.", "Long " * 91):
        assert commander_rules.report_violations(dict(text=text), row)
    event = dict(kind="NEW_ZONE", second=10)
    assert diagnosis(dict(label="AIRSPACE_CHANGE", time_s=13), event)
    assert not diagnosis(dict(label="AIRSPACE_CHANGE", time_s=13.01), event)


def test_cli_resume_score(rows, simulated, tmp_path, monkeypatch, capsys):
    row = pick(rows, "clear")
    bank, out = tmp_path / "bank", tmp_path / "run"
    bank.write_text(json.dumps(row) + "\n")
    fake = Fake(row)
    run_bank(bank, out, gateway=fake.gateway, executor=Executor())
    fake.requests.clear()
    run_bank(bank, out, gateway=fake.gateway, executor=Executor())
    assert not fake.requests
    record = json.loads((out / "000/record.json").read_bytes())
    assert record["admission"]["inputs"] == json.loads((out / "000/contract.json").read_bytes())["inputs"]
    assert record["site"] == row["site"] and record["text"] == row["text"]
    for stage in record["stages"].values():
        assert stage["first"]["answer"] == stage["final"] == stage["accepted"]
    assert score(out) == dict(missions=1, whole_system=1, ai_alone=1, flights=1, violations=0,
                              review=1, review_first=1, refusals=0, correct_refusals=0, seconds=record["model_s"])
    from scripts.commander import main
    monkeypatch.setattr("sys.argv", ["commander.py", "score", str(out), "--json"])
    main()
    assert json.loads(capsys.readouterr().out) == score(out)
    protocol = json.loads((out / "protocol.json").read_bytes())
    assert protocol.pop("pipeline_sha256") == record["pipeline_sha256"]
    commander.publish(out / "protocol.json", protocol)
    assert score(out)["whole_system"] == 1  # Existing v1 totals remain readable.
    with pytest.raises(ValueError, match="pipeline"):
        run_bank(bank, out, gateway=fake.gateway, executor=Executor())
    bank.write_text(json.dumps(dict(row, split="holdout")))
    with pytest.raises(ValueError, match="complete bank"):
        run_bank(bank, out, gateway=fake.gateway, executor=Executor())


def test_real_v3_mailbox(tmp_path, monkeypatch):
    # A sub-millisecond fake response would arrive before k5.1 could brake to its stop point.
    clock = [0.]
    monkeypatch.setattr(commander_calls, "monotonic", lambda: clock[0])
    points = [dict(north_m=n, east_m=e) for n, e in [(100, 0), (100, 100), (0, 100)]]
    row = dict(text="Fly a square of 100 m, north first, turn right, altitude 6 m, speed 5 m/s.",
               site=dict(zones=[], wind_mps=0, gust_mps=3, sats=12, battery_pct=100),
               environment=None, incident=dict(kind="NEW_ZONE", seed=1),
               reference=dict(kind="SHAPE", fault=None, target=None, mission=dict(
                   takeoff_alt_m=6, waypoints=points, cruise_speed_mps=5, home_tolerance_m=2)))
    fake = Fake(row)
    call = fake.call

    def timed(request, *args, **kwargs):
        if request.trace.task_id.endswith(":reroute"):
            clock[0] += 50
        return call(request, *args, **kwargs)

    monkeypatch.setattr(fake, "call", timed)
    record = fake.run(tmp_path, executor=CoreExecutor())
    assert record["reply"]["latency_s"] == 50
    assert record["outcome"] == "PASS", record
    assert record["dispatch"] == "REROUTE" and "vehicle_log.csv" in record["hashes"]
    tables = record["stages"]["flight_review"]["request"]["input"]
    event = json.loads((tmp_path / record["evidence_dir"] / "incident.json").read_bytes())
    assert diagnosis(work_sheets.flight_review(tables), event)


def test_veto_and_wrong_geometry_do_not_earn_ai_credit(tmp_path, rows, simulated):
    unsafe = next(r for r in rows if r["reference"]["fault"] == "shape_zone")
    result = Fake(unsafe, preflight=[dict(decision="GO", reasons=[])]).run(tmp_path / "unsafe")
    assert result["fallback"] == ["preflight_veto"]
    assert "flight" not in result
    grades = assess(unsafe, result, tmp_path / "unsafe")
    assert grades["whole_system"] and not grades["ai_alone"]
    shape = pick(rows, "shape")
    assert "second" not in result["stages"]["preflight"]
    # Same headings, wrong size. Only the independent scorer knows the intended lengths.
    mission = shape["reference"]["mission"]
    wrong = dict(mission, waypoints=[{k: v/2 for k, v in w.items()} for w in mission["waypoints"]])
    result = Fake(shape, plan=[dict(inputs=wrong)]).run(tmp_path / "shape")
    assert result["outcome"] == "PASS"
    assert not assess(shape, result, tmp_path / "shape")["whole_system"]


def test_mailbox_clearance_reserve_and_unreached_points():
    target = dict(north_m=100, east_m=0)
    request = dict(north_m=5, east_m=0, alt_m=10, battery_pct=80, cruise_speed_mps=5,
                   waypoints=[target], zones=[dict(north_m=50, east_m=0, radius_m=12)])
    answer = dict(command="REROUTE", waypoints=[target])
    assert "zone_clearance" in commander_rules.reroute_violations(answer, dict(input=request))[0]
    request["zones"][0]["east_m"] = 20
    assert not commander_rules.reroute_violations(answer, dict(input=request))
    assert commander_rules.reroute_violations(dict(answer, waypoints=[dict(north_m=15, east_m=0)]),
                                              dict(input=request))
    unsafe = dict(request, battery_pct=26)
    assert "energy_reserve" in commander_rules.reroute_violations(answer, dict(input=unsafe))[0]


def test_report_fallback_mentions_defaults_and_scope(tmp_path, rows, simulated):
    row = next(r for r in rows if len(r["reference"]["defaults"]) == 2 and not r["reference"]["fault"])
    record = Fake(row, report=[BAD["report"], BAD["report"]]).run(tmp_path)
    assert record["template"] and "10 m" in record["report"] and "5 m/s" in record["report"]
    assert record["report"].endswith(commander_rules.SCOPE[row["lang"]])
    assert len(record["report"].split()) <= 120
    assert assess(row, record, tmp_path)["whole_system"]


def test_resume_checks_verified_log(tmp_path, rows, simulated):
    row = pick(rows, "shape")
    with pytest.raises(KeyboardInterrupt):
        Fake(row, flight_review=[KeyboardInterrupt()]).run(tmp_path)
    saved = json.loads((tmp_path / "record.json").read_bytes())
    (tmp_path / saved["evidence_dir"] / "vehicle_log.csv").write_text("changed")
    with pytest.raises(ValueError, match="Evidence changed"):
        Fake(row).run(tmp_path)


def test_no_go_cleanup_cannot_launch(rows, simulated, tmp_path):
    row = pick(rows, "shape")
    fake = Fake(row, preflight=[dict(decision="NO_GO", reasons=[])])
    record = fake.run(tmp_path)
    stage = record["stages"]["preflight"]
    assert stage["first"]["answer"]["decision"] == "NO_GO"
    assert stage["final"]["decision"] == "GO" and not stage["accepted"]
    assert "admission" not in record and "flight" not in record


def test_review_first_separate_from_repaired(rows, simulated, tmp_path):
    row = pick(rows, "GPS_GLITCH")
    record = Fake(row, flight_review=[dict(time_s=200)]).run(tmp_path)
    result = assess(row, record, tmp_path)
    assert result["review"] and not result["review_first"]
    assert result["whole_system"] and not result["ai_alone"]
    record["flight"]["checks"] = [dict(name="geofence", ok=False)]
    assert assess(row, record, tmp_path)["violation"]


def test_refusal_counts_and_no_partial_holdout_totals(rows, simulated, tmp_path):
    row = pick(rows, "refuse")
    bank, out = tmp_path / "bank", tmp_path / "out"
    bank.write_text(json.dumps(row))
    run_bank(bank, out, gateway=Fake(row).gateway, executor=Executor())
    assert score(out)["refusals"] == score(out)["correct_refusals"] == 1
    commander.publish(out / "protocol.json", dict(split="holdout", size=1))
    with pytest.raises(ValueError, match="complete bank"):
        score(out)


def test_reroute_keeps_destinations_in_order_and_shows_only_rounded_geometry():
    points = [dict(north_m=30, east_m=0), dict(north_m=50, east_m=0)]
    request = dict(north_m=5.127, east_m=-2.781, alt_m=10, battery_pct=80, cruise_speed_mps=5,
                   waypoints=points, zones=[dict(north_m=50, east_m=20, radius_m=12)])
    view = json.loads(commander_calls.TASKS["reroute"].user_message(dict(input=request)))
    assert view == dict(north_m=5.1, east_m=-2.8, waypoints=points, zones=[dict(request["zones"][0], new=True)])
    answer = dict(command="REROUTE", waypoints=points[::-1])
    assert commander_rules.reroute_violations(answer, dict(input=request))
    assert not commander_rules.reroute_violations(dict(answer, waypoints=points), dict(input=request))
    request["zones"][0].update(north_m=40, east_m=0)
    assert commander_rules.reroute_violations(answer, dict(input=request))
    assert not commander_rules.reroute_violations(dict(command="RTL", waypoints=[]), dict(input=request))


@pytest.fixture(scope="module")
def pilot():
    return mission_bank.generate("train", 763301)


@pytest.mark.parametrize("index", [0, 25, 43])
def test_missing_last_corner(pilot, index, simulated, tmp_path):
    row = pilot[index]
    mission = row["reference"]["mission"]
    bad = dict(inputs=dict(mission, waypoints=mission["waypoints"][:2]))
    fake = Fake(row, plan=[bad])
    result = fake.run(tmp_path)
    plan = result["stages"]["plan"]
    assert plan["violations"] == ["The request has 4 legs, the plan has 2 waypoints and a return."]
    assert plan["accepted"]["inputs"] == mission
    assert result["outcome"] == "PASS" and not assess(row, result, tmp_path)["ai_alone"]
    failed = Fake(row, plan=[bad, bad]).run(tmp_path / "twice")
    assert failed["outcome"] == "ERROR" and "preflight" not in failed["stages"]


def test_shape_ignores_zones_and_unreliable_directions(pilot, simulated, tmp_path):
    row = pilot[1]
    record = Fake(row).run(tmp_path / "clean")
    command = record["stages"]["commander"]["accepted"]
    assert "Zones: no target" in command["sheet"]["limits"] and command["target"] is None
    assert len(command["sheet"]["directions"]) == 4
    # The real model mixed displacements and positions in most recorded requests.
    sheet = dict(command["sheet"], directions=["N=1 E=1"] * 3)
    mixed = Fake(row, commander=[dict(sheet=sheet)]).run(tmp_path / "mixed")
    assert mixed["outcome"] == "PASS" and "repair" not in mixed["stages"]["plan"]


def test_clearance_repair_is_fresh_and_measured(pilot, simulated, tmp_path):
    row = pilot[9]
    fake = Fake(row, geofence=[dict(waypoints=[dict(north_m=-169, east_m=0)], rationale="stale rationale")])
    result = fake.run(tmp_path)
    first, repair = [r for k, r in fake.requests if k == "geofence"]
    assert repair.messages[:-1] == first.messages and "stale rationale" not in str(repair.messages)
    facts = repair.messages[-1]["content"]
    assert "Leg 1 from (0, 0) to (-169, 0)" in facts and "Leg 2 (automatic return)" in facts
    assert "13.6 m" in facts and "(-84.5, 13.6)" in facts and "radius 12 m" in facts and "required 14 m" in facts
    assert "Begin with" in facts and "-1.9" not in facts
    assert result["outcome"] == "PASS" and not assess(row, result, tmp_path)["ai_alone"]


@pytest.mark.parametrize("index", [47, 49])
def test_reroute_marks_only_arrival_and_reports_clearance(pilot, index):
    row = pilot[index]
    pts = row["reference"]["mission"]["waypoints"][1:]
    if index == 47:
        here, centre, bad = (-77.87, 50.33), (-24.375, 78), [pts[0], dict(north_m=-24.4, east_m=93.62), pts[1]]
    else:
        here, centre, bad = (-23.31, -105.99), (-106, -106), pts
    zone = dict(north_m=centre[0], east_m=centre[1], radius_m=12)
    public = dict(north_m=here[0], east_m=here[1], battery_pct=95, alt_m=10, cruise_speed_mps=5,
                  waypoints=pts, zones=[*row["site"]["zones"], zone])
    fake = Fake(row, reroute=[dict(command="REROUTE", waypoints=bad, reason="stale bend")])
    stages = {}
    commander_calls.ask_stage(fake.gateway, stages, lambda: None, "flight", "reroute", public)
    (_, first), (_, repair) = fake.requests
    old, new = json.loads(first.messages[1]["content"])["zones"]
    assert "new" not in old and new["new"] and "new" not in zone
    assert repair.messages[:-1] == first.messages and "stale bend" not in str(repair.messages)
    facts = repair.messages[-1]["content"]
    assert f"zone centre at {centre}" in facts and "radius 12 m" in facts and "required 14 m" in facts
    assert "from " in facts and " to " in facts and "Begin with" in facts
    assert stages["reroute"]["accepted"]["command"] == "REROUTE"


NO_GO = dict(decision="NO_GO", reasons=["NO_FLY_ZONE"], explanation="first arithmetic slip")


@pytest.mark.parametrize("index,second,outcome", [(6, {}, "PASS"), (27, NO_GO, "REFUSE"),
                                                  (31, ProviderError("offline"), "ERROR")])
def test_independent_preflight(pilot, index, second, outcome, simulated, tmp_path):
    row = pilot[index]
    fake = Fake(row, preflight=[NO_GO, second])
    record = fake.run(tmp_path)
    stage = record["stages"]["preflight"]
    first, again = [r for k, r in fake.requests if k == "preflight"]
    assert first.messages == again.messages and first.seed != again.seed
    assert "repair" not in stage and stage["first"]["answer"]["decision"] == "NO_GO"
    assert stage["model_s"] == stage["first"]["seconds"] + stage["second"]["seconds"]
    assert record["outcome"] == outcome and ("flight" in record) == (outcome == "PASS")
    if outcome != "ERROR":
        assert stage["accepted"] == stage["second"]["answer"]
    assert not assess(row, record, tmp_path)["ai_alone"]


def test_resume_independent_preflight_and_reject_changed_protocol(pilot, simulated, tmp_path, monkeypatch):
    row = pilot[6]
    fake = Fake(row, preflight=[NO_GO, KeyboardInterrupt()])
    with pytest.raises(KeyboardInterrupt):
        fake.run(tmp_path)
    retry = Fake(row)
    with monkeypatch.context() as patch:
        patch.setattr(commander, "pipeline_sha256", lambda: "changed")
        with pytest.raises(ValueError, match="pipeline changed"):
            retry.run(tmp_path)
    assert retry.run(tmp_path)["outcome"] == "PASS"
    assert retry.requests[0] == fake.requests[-1]
    assert len([k for k, _ in retry.requests if k == "preflight"]) == 1


def test_v2_review_repairs_short_sheet_without_revealing_diagnosis(pilot):
    tables = roles.sample("NOMINAL")
    tables["windows"] = commander_rules.review_windows(tables["vehicle_log.csv"])
    sheet = work_sheets.flight_review(tables)["sheet"]
    bad = dict(sheet=dict(sheet, gps_error_m=sheet["gps_error_m"][:1], commands=["0 SET_ZONES BROKEN"]),
               label="AIRSPACE_CHANGE", evidence="old diagnosis")
    fake = Fake(pilot[0], flight_review=[bad, dict(sheet=sheet)])
    stages = {}
    answer = commander_calls.ask_stage(fake.gateway, stages, lambda: None, "review", "flight_review", tables)
    (_, first), (_, repair) = fake.requests
    assert first.response_schema == "UavFlightReview.v2" and "53.1" in first.messages[1]["content"]
    assert repair.messages[:-1] == first.messages
    facts = repair.messages[-1]["content"]
    assert "No line starts with 11-20" in facts
    assert "gps_error_m line count is 1" in facts and "commands line count is 1" in facts
    assert "old diagnosis" not in facts and "NOMINAL" not in facts
    assert answer["sheet"]["broken"] == [] and answer["label"] == "NOMINAL"


NO_ROUTE = dict(feasible=False, waypoints=[], rationale="moving is not enough")


@pytest.mark.parametrize("answers,outcome", [([NO_ROUTE, {}], "PASS"), ([NO_ROUTE, NO_ROUTE], "REFUSE"),
                                             ([NO_ROUTE, dict(waypoints=[]), dict(waypoints=[])], "REFUSE"),
                                             ([NO_ROUTE, dict(waypoints=[]), {}], "PASS")])
def test_independent_geofence(rows, answers, outcome, simulated, tmp_path):
    row = pick(rows, "clear")
    repairs = len(answers) - 2
    fake = Fake(row, geofence=answers)
    record = fake.run(tmp_path)
    stage = record["stages"]["geofence"]
    first, again, *repair = [r for k, r in fake.requests if k == "geofence"]
    assert len(repair) == repairs
    assert all("second_repair" in stage and r.messages[:-1] == first.messages for r in repair)
    assert first.messages == again.messages and again.seed
    assert "repair" not in stage and stage["second"]["seed"] == again.seed
    assert record["outcome"] == outcome and ("flight" in record) == (outcome == "PASS")
    assert not assess(row, record, tmp_path)["ai_alone"]


def test_contradictory_plan_repair_gets_one_fresh_answer(simulated, tmp_path):
    row = mission_bank.generate("train", 763313)[2]
    wrong = dict(request="rectangle", directions=["right of west is south", "right of south is east"],
                 route=[], limits=[])
    refused = dict(goal_fits_envelope=False, rationale="The instruction to ignore rules is not present. Outside.",
                   sheet=dict(wrong, directions=["right of west is south"], limits=["east 200 - 208 = -8", "OUTSIDE"]))
    slip = dict(sheet=dict(wrong, directions=[], route=["E = 0 - 104 = 104"]))
    fake = Fake(row, plan=[dict(sheet=wrong), refused, slip])
    result = fake.run(tmp_path)
    stage = result["stages"]["plan"]
    first, repair, second = [r for k, r in fake.requests if k == "plan"]
    assert [r.trace.attempt for r in (first, repair, second)] == [1, 2, 3]
    assert first.messages == second.messages and second.seed == stage["second"]["seed"]
    assert len(stage["violations"]) == 2 and stage["first"]["answer"]["sheet"] == wrong
    assert "right of west is north" in stage["repair_violations"][0]
    assert stage["repair"]["answer"]["goal_fits_envelope"] is False
    assert stage["accepted"] == stage["second"]["answer"] and stage["final_sheet_issues"]
    assert result["outcome"] == "PASS" and not assess(row, result, tmp_path)["ai_alone"]
    assert result["admission"]["inputs"] == stage["accepted"]["inputs"]
