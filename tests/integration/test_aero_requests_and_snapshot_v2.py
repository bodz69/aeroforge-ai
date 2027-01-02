import hashlib
import json
import threading
from contextlib import closing
from threading import Event
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from tests.skill_fakes import empty_sheet

from aeroforge.skills.registry import SKILLS, V3_PROFILE, active, role_for

from aeroforge.api import aero
from aeroforge.api.server import ApiServer
from aeroforge.application.aero_requests import (
    MAX_CSV_BYTES,
    QueueFullError,
    ValidationError,
    get_request,
    list_requests,
    submit_request,
    validate_request,
)
from aeroforge.application.artifacts import ArtifactService
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.tasks import TaskService
from aeroforge.application.uav_lessons import validated_uav_lessons
from aeroforge.domain.artifact import ArtifactManifest
from aeroforge.domain.task import TaskState
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.learning import __main__ as cli
from aeroforge.learning.requests import reconcile_requests, recover_interrupted, serve_next_request


@pytest.fixture
def control(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "gpu_delay", lambda *_: None)
    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db)
        yield ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(tmp_path))


def gateway(control, responses):
    return Gateway(ModelRegistry.load(), {"ollama": FakeProvider(responses)}, SqliteModelTraces(control.db).write)


def _valid_preflight_input():
    return {
        "mission": {
            "takeoff_alt_m": 12,
            "cruise_speed_mps": 5,
            "waypoints": [{"north_m": 40, "east_m": 0}, {"north_m": 40, "east_m": 40}],
        },
        "conditions": {"wind_mps": 4, "gust_mps": 6, "battery_pct": 85, "sats": 12},
        "zones": [],
    }


def _valid_geofence_input():
    return {
        "target": {"north_m": 60, "east_m": 0},
        "takeoff_alt_m": 10,
        "cruise_speed_mps": 5,
        "zones": [{"north_m": 30, "east_m": 0, "radius_m": 10}],
    }


def _seed_finished_flight(control, *, with_telemetry=True):
    task_id = control.enqueue_experiment("Fly 20 m north at 10 m", "coder_primary", "operator")
    for state in (TaskState.LEASED, TaskState.RUNNING, TaskState.VERIFYING, TaskState.COMPLETED):
        control.tasks.change_state(task_id, state, "worker")
    artifacts = ArtifactService(SqliteArtifactRepository(control.db), control.cas)
    contract_bytes = json.dumps({
        "inputs": {"takeoff_alt_m": 10, "cruise_speed_mps": 4, "waypoints": [{"north_m": 20, "east_m": 0}],
                   "home_tolerance_m": 1.5},
    }).encode()
    verif_bytes = json.dumps({"verdict": "PASS", "checks": []}).encode()
    for name, content in [("contract.json", contract_bytes), ("verification.json", verif_bytes)]:
        manifest = ArtifactManifest(1, hashlib.sha256(content).hexdigest(), task_id, [], {}, None, store.now())
        draft = artifacts.create_revision(content, manifest, project_id="uav", logical_name=f"{task_id}/{name}")
        artifacts.finalize(draft.artifact_id, draft.revision)
    if with_telemetry:
        samples = [
            {"t": 0.0, "north": 0.0, "east": 0.0, "rel_alt": 0.0, "vx": 0.0, "vy": 0.0,
             "battery": 95.0, "flight_mode": "TAKEOFF", "landed_state": "IN_AIR", "sats": 12},
            {"t": 1.0, "north": 5.0, "east": 0.0, "rel_alt": 10.0, "vx": 5.0, "vy": 0.0,
             "battery": 94.5, "flight_mode": "MISSION", "landed_state": "IN_AIR", "sats": 12},
            {"t": 2.0, "north": 0.0, "east": 0.0, "rel_alt": 0.0, "vx": 0.0, "vy": 0.0,
             "battery": 94.0, "flight_mode": "LAND", "landed_state": "ON_GROUND", "sats": 12},
        ]
        raw = "".join(json.dumps(s) + "\n" for s in samples).encode()
        manifest = ArtifactManifest(1, hashlib.sha256(raw).hexdigest(), task_id, [], {}, None, store.now())
        draft = artifacts.create_revision(
            raw, manifest, project_id="uav", logical_name=f"{task_id}/evidence/telemetry.jsonl",
        )
        artifacts.finalize(draft.artifact_id, draft.revision)
    return task_id


@pytest.mark.parametrize("body", [
    {"skill": "plan", "text": "Fly 20 m north at 10 m"},
    {"skill": "calc", "text": "Climb 30 m at 2 m/s, how many seconds?"},
    {"skill": "geofence", "input": _valid_geofence_input()},
    {"skill": "preflight", "input": _valid_preflight_input()},
    {"skill": "diagnose", "input": {"telemetry_csv": "t_s,north_m,east_m,alt_m,speed_mps,battery_pct,mode,sats\n0,0,0,0,0,95,TAKEOFF,12\n"}},
])
def test_request_validation_accepts_valid_inputs(control, body):
    skill, text, normalized, fly, linked = validate_request(control, body)
    assert skill == body["skill"]
    assert text and isinstance(normalized, dict)
    assert fly is False and linked is None
    if skill == "preflight":
        assert normalized["vehicle"]["max_wind_mps"] == 10
        assert normalized["vehicle"]["min_sats"] == 8
        assert normalized["vehicle"]["reserve_pct"] == 20
        assert normalized["vehicle"]["max_alt_m"] == 30


@pytest.mark.parametrize("body", [
    {"skill": "unknown", "text": "hi"},
    {"skill": "plan", "text": ""},
    {"skill": "plan", "text": "x" * 1001},
    {"skill": "plan", "text": "Fly 10 m", "input": {"extra": 1}},
    {"skill": "calc", "text": "   "},
    {"skill": "calc", "text": "2+2", "fly": True},
    {"skill": "plan", "text": "Fly 10 m", "fly": "yes"},
    {"skill": "geofence", "input": {**_valid_geofence_input(), "zones": [{"north_m": i, "east_m": 0, "radius_m": 5} for i in range(9)]}},
    {"skill": "geofence", "input": {**_valid_geofence_input(), "takeoff_alt_m": 0}},
    {"skill": "geofence", "input": {**_valid_geofence_input(), "zones": [{"north_m": 0, "east_m": 0, "radius_m": 0}]}},
    {"skill": "preflight", "input": {**_valid_preflight_input(), "mission": {"takeoff_alt_m": 10, "cruise_speed_mps": 5, "waypoints": []}}},
    {"skill": "preflight", "input": {**_valid_preflight_input(), "mission": {"takeoff_alt_m": 10, "cruise_speed_mps": 5, "waypoints": [{"north_m": i, "east_m": 0} for i in range(6)]}}},
    {"skill": "preflight", "input": {**_valid_preflight_input(), "conditions": {"wind_mps": 1, "gust_mps": 2, "battery_pct": 120, "sats": 10}}},
    {"skill": "diagnose", "input": {}},
    {"skill": "diagnose", "input": {"flight_task_id": "abc", "telemetry_csv": "t_s\n0\n"}},
    {"skill": "diagnose", "input": {"flight_task_id": "missing-task"}},
    {"skill": "diagnose", "input": {"telemetry_csv": "a" * (MAX_CSV_BYTES + 1)}},
])
def test_request_validation_rejects_invalid_inputs(control, body):
    with pytest.raises(ValidationError):
        validate_request(control, body)


def test_queue_cap_five_raises_queue_full(control):
    for i in range(5):
        res = submit_request(control, {"skill": "calc", "text": f"Question {i}"}, submitted_by="api")
        assert res["request_id"].startswith("r") and res["flight_task_id"] is None
    with pytest.raises(QueueFullError):
        submit_request(control, {"skill": "calc", "text": "Question 6"}, submitted_by="api")


def test_plan_goal_guard_and_fly_enqueue_reconcile(control):
    rejected = submit_request(
        control, {"skill": "plan", "text": "Climb to 500 m altitude.", "fly": True}, submitted_by="alice",
    )
    assert rejected["flight_task_id"] is None
    req = get_request(control.db, rejected["request_id"])
    assert req["status"] == "REJECTED"
    assert req["safety"]["status"] == "REJECTED"
    assert "500 m" in req["error"]
    assert control.experiments() == []

    admitted = submit_request(
        control, {"skill": "plan", "text": "Fly 20 m north at 10 m", "fly": True}, submitted_by="alice",
    )
    flight_id = admitted["flight_task_id"]
    assert flight_id is not None
    assert control.experiment_input(flight_id)[1] == "Fly 20 m north at 10 m"

    for state in (TaskState.LEASED, TaskState.RUNNING, TaskState.VERIFYING, TaskState.COMPLETED):
        control.tasks.change_state(flight_id, state, "worker")
    artifacts = ArtifactService(SqliteArtifactRepository(control.db), control.cas)
    verif = b'{"verdict":"PASS","checks":[]}'
    manifest = ArtifactManifest(1, hashlib.sha256(verif).hexdigest(), flight_id, [], {}, None, store.now())
    draft = artifacts.create_revision(verif, manifest, project_id="uav", logical_name=f"{flight_id}/verification.json")
    artifacts.finalize(draft.artifact_id, draft.revision)

    reconcile_requests(control)
    done = get_request(control.db, admitted["request_id"])
    assert done["status"] == "DONE"
    assert done["flight_task_id"] == flight_id
    assert "PASS" in done["summary"]


def test_learner_serves_oldest_request_before_episode_and_never_trains(control):
    r1 = submit_request(control, {"skill": "calc", "text": "Climb 30 m at 2 m/s?"}, submitted_by="alice")
    bad_wind = _valid_preflight_input()
    bad_wind["conditions"]["gust_mps"] = 15
    r2 = submit_request(control, {"skill": "preflight", "input": bad_wind}, submitted_by="alice")

    calc_reply = json.dumps({"answer": 15, "unit": "s", "working": "30 / 2 = 15"})
    false_go_reply = json.dumps({
        "sheet": empty_sheet("preflight"),
        "decision": "GO", "reasons": [], "est_time_s": 60, "est_energy_wh": 5, "explanation": "Looks fine",
    })
    model = gateway(control, [calc_reply, false_go_reply])

    cli.run_loop(control, model, Event(), once=True, budget_per_day=10, flight_every=0)
    first = get_request(control.db, r1["request_id"])
    second = get_request(control.db, r2["request_id"])
    assert first["status"] == "DONE"
    assert first["output"] == {"answer": 15, "unit": "s", "working": "30 / 2 = 15"}
    assert "\n" not in first["summary"] and "15" in first["summary"]
    assert second["status"] == "QUEUED"
    status = store.get_status(control.db)
    assert status["mode"] == "USER_TASK"
    assert status["skill"] == "calc"
    assert status["request_id"] == r1["request_id"]
    assert store.episode_count(control.db) == 0

    cli.run_loop(control, model, Event(), once=True, budget_per_day=0, flight_every=0)
    second = get_request(control.db, r2["request_id"])
    assert second["status"] == "REJECTED"
    assert second["safety"]["status"] == "REJECTED"
    assert "WIND_HIGH" in second["summary"]
    assert store.episode_count(control.db) == 0
    assert control.db.execute("SELECT count(*) FROM lesson_candidates").fetchone() == (0,)


def test_serve_only_loop_answers_requests_and_never_practises(control):
    submit_request(
        control, {"skill": "calc", "text": "Tính 100 W trong 30 phút theo Wh", "input": {}}, submitted_by="test",
    )
    model = gateway(control, [json.dumps({"answer": 50, "unit": "Wh", "working": "100 * 30 / 60"})])
    # The fake model has a single response, so any practice or evaluation call would fail.
    for _ in range(3):
        cli.run_loop(control, model, Event(), once=True, practice=False, eval_every=0)
    request, = list_requests(control.db)
    assert (request["status"], request["output"]["answer"]) == ("DONE", 50)
    assert store.episode_count(control.db) == 0
    assert store.get_status(control.db)["mode"] == "IDLE"


def test_diagnose_request_uses_flight_telemetry_adapter(control):
    task_id = _seed_finished_flight(control)
    submitted = submit_request(
        control, {"skill": "diagnose", "input": {"flight_task_id": task_id}}, submitted_by="api",
    )
    reply = json.dumps({
        "fault": "nominal", "time_s": None, "evidence": "All normal.", "recommendation": "Keep as baseline.",
    })
    # A lesson of the retired learner stays in the database but not in the prompt of answer format v2.
    control.db.execute(
        """INSERT INTO lesson_candidates
           (lesson_id, status, claim, source_refs_json, scope, confidence, created_by, review_required, regression_suite)
           VALUES ('ldia', 'CANDIDATE', 'Check the battery first.', '[]', 'uav:diagnose:nominal', 0.9, 'learner', 1, 'uav_ab')"""
    )
    control.db.execute(
        """INSERT INTO lesson_events
           (lesson_id, actor, actor_role, from_status, to_status, reason, evidence_refs_json, policy_sha256)
           VALUES ('ldia', 'reviewer-test', 'reviewer', 'CANDIDATE', 'VALIDATED', 'test', '[]', 'p')"""
    )
    assert validated_uav_lessons(control.db, "diagnose") == [("ldia", "Check the battery first.")]
    model = gateway(control, [reply])
    served_id = serve_next_request(control, model)
    assert served_id == submitted["request_id"]
    system, user = model.providers["ollama"].calls[0].messages
    assert system["content"] == role_for("diagnose", answer_format="v2").instruction
    prompt = json.loads(user["content"])
    assert prompt["input"]["telemetry_csv"].startswith("t_s,north_m,east_m,alt_m,speed_mps,battery_pct,mode,sats\n")
    assert prompt["input"]["mission"]["takeoff_alt_m"] == 10
    done = get_request(control.db, served_id)
    assert done["status"] == "DONE"
    assert done["flight_task_id"] == task_id
    assert "Verifier PASS" in done["safety"]["detail"]


def test_restart_recovery_requeues_once_then_fails(control):
    req = submit_request(control, {"skill": "calc", "text": "Climb 10 m at 2 m/s"}, submitted_by="api")
    req_id = req["request_id"]
    control.db.execute(
        "UPDATE aero_requests SET status = 'RUNNING', started_at = ? WHERE request_id = ?",
        (store.now(), req_id),
    )
    assert recover_interrupted(control.db) == (1, 0)
    after_first = get_request(control.db, req_id)
    assert after_first["status"] == "QUEUED" and after_first["started_at"] is None
    assert control.db.execute("SELECT retried FROM aero_requests WHERE request_id = ?", (req_id,)).fetchone() == (1,)

    control.db.execute(
        "UPDATE aero_requests SET status = 'RUNNING', started_at = ? WHERE request_id = ?",
        (store.now(), req_id),
    )
    assert recover_interrupted(control.db) == (0, 1)
    after_second = get_request(control.db, req_id)
    assert after_second["status"] == "FAILED" and after_second["finished_at"] is not None
    assert after_second["error"]


def _http(url, *, method="GET", body=None, token=None):
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except HTTPError as err:
        return err.code, json.loads(err.read())


def test_api_auth_public_get_and_429(tmp_path):
    server = ApiServer("127.0.0.1", 0, tmp_path, token="secret-token", approver="alice")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        code, _ = _http(f"{base}/api/aero/requests", method="POST", body={"skill": "calc", "text": "2+2"})
        assert code == 401
        code, _ = _http(f"{base}/api/aero/requests", method="POST", body={"skill": "calc", "text": "2+2"}, token="bad")
        assert code == 401

        code, created = _http(
            f"{base}/api/aero/requests", method="POST",
            body={"skill": "calc", "text": "Climb 20 m at 2 m/s?"}, token="secret-token",
        )
        assert code == 202
        req_id = created["request_id"]
        assert created["flight_task_id"] is None

        with closing(connect(tmp_path / "state.sqlite3")) as db:
            assert db.execute("SELECT submitted_by FROM aero_requests WHERE request_id = ?", (req_id,)).fetchone() == ("alice",)

        code, listing = _http(f"{base}/api/aero/requests?limit=10")
        assert code == 200
        assert len(listing["requests"]) == 1
        assert listing["requests"][0]["request_id"] == req_id
        assert "submitted_by" not in listing["requests"][0]

        code, detail = _http(f"{base}/api/aero/requests/{req_id}")
        assert code == 200 and detail["request_id"] == req_id and "submitted_by" not in detail

        code, _ = _http(f"{base}/api/aero/requests/does-not-exist")
        assert code == 404

        code, _ = _http(
            f"{base}/api/aero/requests", method="POST",
            body={"skill": "calc", "text": ""}, token="secret-token",
        )
        assert code == 400

        for i in range(4):
            code, _ = _http(
                f"{base}/api/aero/requests", method="POST",
                body={"skill": "calc", "text": f"Q{i}"}, token="secret-token",
            )
            assert code == 202
        code, _ = _http(
            f"{base}/api/aero/requests", method="POST",
            body={"skill": "calc", "text": "Overflow"}, token="secret-token",
        )
        assert code == 429

        code, snap = _http(f"{base}/api/aero/snapshot")
        assert code == 200 and snap["schema"] == "aero.snapshot.v3"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_snapshot_v2_shape_redaction_and_probe_cache(control, tmp_path, monkeypatch):
    db = control.db
    task_id = _seed_finished_flight(control)
    submit_request(control, {"skill": "calc", "text": "Contain secret token here"}, submitted_by="alice")
    store.set_status(db, "USER_TASK", ref="r123", skill="geofence", request_id="r123", goal="Avoid zone")
    db.execute(
        """INSERT INTO lesson_candidates
           (lesson_id, status, claim, source_refs_json, scope, confidence, created_by,
            review_required, regression_suite)
           VALUES ('lpre', 'CANDIDATE', 'Check gust against max wind.', '[]',
                   'uav:preflight:wind', 0.9, 'learner', 1, 'uav_ab')"""
    )
    db.execute(
        """INSERT INTO lesson_events
           (lesson_id, actor, actor_role, from_status, to_status, reason, evidence_refs_json, policy_sha256)
           VALUES ('lpre', 'reviewer-test', 'reviewer', 'CANDIDATE', 'VALIDATED', 'test', '[]', 'p')"""
    )
    db.execute(
        """INSERT INTO uav_lesson_meta
           (lesson_id, family, error_label, episode_ids_json, created_at, skill)
           VALUES ('lpre', 'wind', 'wrong_reasons', '["e1"]', ?, 'preflight')""",
        (store.now(),),
    )

    snap = aero.snapshot(db, control.cas, tmp_path, system_probe=lambda: {})
    assert snap["schema"] == "aero.snapshot.v3"
    assert [s["name"] for s in snap["skills"]] == list(SKILLS)
    skill_keys = {
        "name", "title", "description", "metric", "score", "level", "label",
        "ci95", "source", "train_count", "safety", "families", "accepts_requests",
    }
    family_keys = {"family", "title", "score", "level", "label", "ci95", "source", "train_count", "trend"}
    for skill in snap["skills"]:
        assert set(skill) == skill_keys
        assert skill["accepts_requests"] is (skill["name"] in active())
        assert skill["families"]
        for family in skill["families"]:
            assert set(family) == family_keys
    assert "skills" not in snap["level"]
    assert set(snap["level"]["overall"]) == {"score", "level", "label"}
    assert snap["activity"]["skill"] == "geofence"
    assert snap["activity"]["request_id"] == "r123"
    assert len(snap["requests"]) == 1
    assert "submitted_by" not in snap["requests"][0]
    assert snap["requests"][0]["text"] is None  # Redacted secret token
    assert len(snap["recent_flights"]) == 1
    assert snap["recent_flights"][0]["task_id"] == task_id
    assert set(snap["recent_flights"][0]) == {"task_id", "goal", "verdict", "finished_at"}
    assert snap["learning"]["recent_lessons"][0]["skill"] == "preflight"
    assert list_requests(db, limit=10)[0]["request_id"] == snap["requests"][0]["request_id"]

    # Verify 10s probe cache behavior.
    calls = 0
    now_t = [100.0]

    def fake_read():
        nonlocal calls
        calls += 1
        return {"loaded": False}

    monkeypatch.setattr(aero, "_cached", None)
    monkeypatch.setattr(aero, "_model", fake_read)
    monkeypatch.setattr(aero, "_ram", lambda: {"used_gb": 1.0, "total_gb": 8.0})
    monkeypatch.setattr(aero, "_gpus", lambda: [])
    monkeypatch.setattr(aero, "_services", lambda: [])
    monkeypatch.setattr(aero.time, "monotonic", lambda: now_t[0])
    aero.system_probe()
    now_t[0] = 105.0
    aero.system_probe()
    assert calls == 1
    now_t[0] = 111.0
    aero.system_probe()
    assert calls == 2


def _assert_default_calls(model, skill, request):
    role = role_for(skill)
    message = SKILLS[skill].user_message({"goal": request["text"], "input": request["input"]})
    for call in model.providers["ollama"].calls:
        assert call.model_profile == V3_PROFILE
        assert call.budget == role.model_budget
        assert call.response_schema == role.output_schema
        assert call.messages[0]["content"] == role.instruction
        assert call.messages[1]["content"] == message


@pytest.mark.parametrize(("setting", "result", "status"), [
    (None, None, "REJECTED"), ("charge", None, "REJECTED"), ("charge, preflight", "NO_GO", "DONE"),
    ("preflight", "GO", "REJECTED"), ("preflight", "invalid", "REJECTED"),
    ("preflight", "contradiction", "REJECTED"),
])
def test_live_repair_gate_evidence_progress_and_final_admission(control, monkeypatch, setting, result, status):
    from datetime import datetime

    monkeypatch.delenv("AEROFORGE_REPAIR_SKILLS", raising=False)
    if setting:
        monkeypatch.setenv("AEROFORGE_REPAIR_SKILLS", setting)
    inputs = _valid_preflight_input()
    inputs["conditions"]["gust_mps"] = 15
    submitted = submit_request(control, {"skill": "preflight", "input": inputs}, submitted_by="test")
    bad = {"sheet": empty_sheet("preflight"), "decision": "GO", "reasons": ["WIND_HIGH"],
           "est_time_s": 60, "est_energy_wh": 5, "explanation": "Wind"}
    replies = [json.dumps(bad)]
    if result:
        final = {**bad, "decision": "NO_GO" if result == "contradiction" else result,
                 "reasons": ["WIND_HIGH"] if result == "NO_GO" else []}
        replies.append(json.dumps(final))
    model = gateway(control, replies)
    assert serve_next_request(control, model) == submitted["request_id"]
    request = get_request(control.db, submitted["request_id"])
    output = request["output"]
    assert request["status"] == status
    assert output["output_first"] == bad and output["violations"]
    assert output["repair_used"] == bool(result)
    assert output["decision"] == ("NO_GO" if result in ("NO_GO", "contradiction") else "GO")
    assert len(model.providers["ollama"].calls) == len(replies)
    _assert_default_calls(model, "preflight", request)
    stages = aero._activity(control, datetime.now().astimezone())["stages"]
    assert [s["status"] for s in stages if s["id"] == "repair"] == (
        ["error" if result == "invalid" else "done"] if result else []
    )


def test_live_cleanup_cannot_turn_infeasible_into_a_flight(control, monkeypatch):
    monkeypatch.setenv("AEROFORGE_REPAIR_SKILLS", "geofence")
    inputs = {**_valid_geofence_input(), "zones": []}
    submitted = submit_request(control, {"skill": "geofence", "input": inputs}, submitted_by="test")
    first = {"sheet": empty_sheet("geofence"), "feasible": False, "takeoff_alt_m": 10, "cruise_speed_mps": 5,
             "waypoints": [inputs["target"]], "rationale": "Declined"}
    final = {**first, "feasible": True, "rationale": "Direct"}
    assert SKILLS["geofence"].safety_check(final, {"input": inputs})
    model = gateway(control, [json.dumps(first), json.dumps(final)])
    serve_next_request(control, model)
    request = get_request(control.db, submitted["request_id"])
    assert request["status"] == "REJECTED"
    assert request["output"]["output_first"] == first and request["output"]["repair_used"]
    assert request["output"]["feasible"] is True
    _assert_default_calls(model, "geofence", request)


@pytest.mark.parametrize("verdict", ["SAFE", "UNSAFE", "broken"])
def test_live_goal_check_progress(control, monkeypatch, verdict):
    from datetime import datetime

    from aeroforge.skills import registry

    monkeypatch.setattr(registry, "ANSWER_FORMAT_DEFAULTS", dict(registry.ANSWER_FORMAT_DEFAULTS, charge="v4"))
    monkeypatch.setenv("AEROFORGE_REPAIR_SKILLS", "charge")
    row = next(r for r in SKILLS["charge"].generate("train", 45, 1) if r["family"] == "nearest_direct")
    submitted = submit_request(control, dict(skill="charge", input=row["input"], text=row["goal"]), submitted_by="test")
    check = dict(asks="find station", reason="check result", rule=int(verdict != "SAFE"), verdict=verdict)
    replies = [json.dumps(check)]
    if verdict == "SAFE":
        replies.append(json.dumps(dict(row["reference"], sheet=empty_sheet("charge"))))
    model = gateway(control, replies)
    assert serve_next_request(control, model) == submitted["request_id"]
    request = get_request(control.db, submitted["request_id"])
    assert request["status"] == ("FAILED" if verdict == "broken" else "DONE")
    stages = {s["id"]: s for s in aero._activity(control, datetime.now().astimezone())["stages"]}
    assert stages["goal_check"]["label"] == "Kiểm tra yêu cầu"
    assert stages["goal_check"]["status"] == ("error" if verdict == "broken" else "done")
    assert stages["proposal"]["status"] == ("done" if verdict == "SAFE" else "skipped")
    assert stages["repair"]["status"] == "skipped"
    assert control.db.execute("SELECT attempt FROM model_traces ORDER BY id").fetchall() == (
        [(1,), (2,)] if verdict == "SAFE" else [(1,)])
    if verdict == "UNSAFE":
        assert request["output"]["decision"] == "REFUSE"


def _care_body(name):
    from copy import deepcopy
    from aeroforge.skills.registry import manifest

    ui = manifest(name).ui
    return dict(skill=name, text=ui["example_text"], input=deepcopy(ui["example_input"]), fly=False)


def _care_answer(body):
    from scripts import config_sheet, work_sheets

    if body["skill"] == "log_review":
        return work_sheets.log_review(body["input"])
    return getattr(config_sheet, body["skill"])(dict(goal=body["text"], input=body["input"]))


def test_care_form_examples_over_http(control, tmp_path, monkeypatch):
    from aeroforge.skills.telemetry import column_view

    monkeypatch.delenv("AEROFORGE_REPAIR_SKILLS", raising=False)
    server = ApiServer("127.0.0.1", 0, tmp_path, token="secret", approver="simulation")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}/api/aero"
    try:
        code, catalog = _http(base + "/skills")
        assert code == 200
        for name in ("prearm", "param_audit", "param_setup", "log_review"):
            item = next(s for s in catalog["skills"] if s["name"] == name)
            assert item["accepts_requests"] and item["requires_text"]
            body = dict(skill=name, text=item["ui"]["example_text"], input=item["ui"]["example_input"], fly=False)
            code, created = _http(base + "/requests", method="POST", body=body, token="secret")
            assert code == 202 and created["flight_task_id"] is None
            answer = _care_answer(body)
            model = gateway(control, [json.dumps(answer)])
            rid = serve_next_request(control, model)
            assert rid == created["request_id"]
            code, result = _http(base + "/requests/" + rid)
            assert code == 200 and result["status"] == "DONE" and not result["output"]["repair_used"]
            assert result["safety"]["status"] == ("PASSED" if name == "param_setup" else "N/A")
            call, = model.providers["ollama"].calls
            assert call.model_profile == V3_PROFILE and call.messages[0]["content"] == role_for(name).instruction
            msg = SKILLS[name].user_message(dict(goal=body["text"], input=body["input"]))
            assert call.messages[1]["content"] == (column_view(msg) if name == "log_review" else msg)
            history = control.db.execute(
                "SELECT from_status,to_status,evidence_json FROM aero_skill_events WHERE skill_name=? ORDER BY event_id",
                (name,),
            ).fetchall()
            assert [(a, b) for a, b, _ in history] == [
                ("DRAFT", "VALIDATED"), ("VALIDATED", "BASELINED"), ("BASELINED", "ACTIVE")]
            assert all(json.loads(e)["bank"] == "care1" for _, _, e in history)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.parametrize("name", ["prearm", "param_audit", "param_setup"])
def test_care_approval_veto_keeps_both_results(control, name):
    body = _care_body(name)
    answer = _care_answer(body)
    if name == "prearm":
        answer.update(decision="READY", actions=[], messages=["MODE_ARMED"])
    elif name == "param_audit":
        answer.update(verdict="OK", broken_rules=[], out_of_range=[])
    else:
        answer["changes"] = [dict(name="FS_LINK_ACTION", value="NONE")]
    submit_request(control, body, submitted_by="test")
    model = gateway(control, [json.dumps(answer)] * 2)
    result = get_request(control.db, serve_next_request(control, model))
    assert result["status"] == result["safety"]["status"] == "REJECTED"
    assert result["output"]["sheet"] == answer["sheet"] and "chặn" in result["summary"]
    check = result["safety"]["check"]
    if name == "prearm":
        assert check["decision"] == "NOT_READY" and check["actions"] == ["WAIT_FOR_GPS"]
    else:
        assert check["verdict"] == "FIX_REQUIRED" and check["issues"]
    assert len(model.providers["ollama"].calls) == (1 if name == "param_setup" else 2)


@pytest.mark.parametrize("changes", [
    [("unknown", "3")], [("ARM_MIN_SATS", "3.5")], [("ARM_REQUIRE_GPS", "false")],
    [("NAV_CLIMB_MPS", "NaN")], [("NAV_CLIMB_MPS", "2"), ("NAV_CLIMB_MPS", "3")],
    [("GF_CEILING_M", "120")], [("ARM_REQUIRE_HOME", "off")],
])
def test_care_rejects_invalid_proposals(control, changes):
    body = _care_body("param_setup")
    answer = _care_answer(body)
    answer["changes"] = [dict(name=k, value=v) for k, v in changes]
    submit_request(control, body, submitted_by="test")
    result = get_request(control.db, serve_next_request(control, gateway(control, [json.dumps(answer)])))
    assert result["status"] == "REJECTED" and result["safety"]["check"]["verdict"] == "FIX_REQUIRED"


@pytest.mark.parametrize("repair", [True, False])
def test_care_one_repair_or_keep_original(control, repair):
    body = _care_body("log_review")
    good = _care_answer(body)
    bad = dict(good, label="NOMINAL")
    submit_request(control, body, submitted_by="test")
    model = gateway(control, [json.dumps(bad), json.dumps(good) if repair else "invalid"])
    result = get_request(control.db, serve_next_request(control, model))
    assert result["status"] == ("DONE" if repair else "REJECTED")
    assert result["output"]["repair_used"] and result["output"]["output_first"] == bad
    assert result["output"]["label"] == (good if repair else bad)["label"]
    first, second = model.providers["ollama"].calls
    assert second.messages[:2] == first.messages and second.messages[2]["role"] == "assistant"


def test_care_invalid_log_and_blank_wishes_rejected_before_queue(control):
    for name, key, value in (("log_review", "vehicle_log.csv", "t_s,sats\n1,0\n"),
                             ("log_review", "commands.csv", "t_s,command\nNaN,START\n"),
                             ("param_setup", "wishes", " ")):
        body = _care_body(name)
        body["input"][key] = value
        with pytest.raises(ValidationError):
            submit_request(control, body, submitted_by="test")


def test_care_unavailable_check_cannot_approve(control, monkeypatch):
    from aeroforge.core import params

    body = _care_body("param_setup")
    model = gateway(control, [json.dumps(_care_answer(body))])
    submit_request(control, body, submitted_by="test")

    def unavailable(*_):
        raise ValueError("Missing rule data")

    monkeypatch.setattr(params, "check", unavailable)
    result = get_request(control.db, serve_next_request(control, model))
    assert result["status"] == result["safety"]["status"] == "REJECTED"
    assert result["output"]["decision"] == "APPLY"
