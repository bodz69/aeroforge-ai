import hashlib
import json
import signal
import sys
from contextlib import closing
from random import Random
from threading import Event

import pytest
from tests.skill_fakes import empty_sheet

from aeroforge.application.artifacts import ArtifactService
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.tasks import TaskService
from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.domain.artifact import ArtifactManifest
from aeroforge.domain.model import ProviderError
from aeroforge.domain.task import TaskState
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.learning import __main__ as cli
from aeroforge.learning import episode
from aeroforge.learning.curriculum import pick_family
from aeroforge.research.taskbank import sample_train
from aeroforge.skills.registry import V3_PROFILE, get, role_for


@pytest.fixture
def control(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "gpu_delay", lambda *_: None)
    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db)
        yield ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(tmp_path))


def gateway(control, responses):
    return Gateway(ModelRegistry.load(), {"ollama": FakeProvider(responses)}, SqliteModelTraces(control.db).write)


def proposal(task, *, v1=False):
    ref = task["reference"]
    return json.dumps({
        **({} if v1 else {"sheet": empty_sheet("plan")}),
        "rationale": "Test", "goal_fits_envelope": True,
        "inputs": {**ref, "cruise_speed_mps": ref["cruise_speed_mps"] or 4, "home_tolerance_m": 1},
    })


def stages(db):
    return {s["id"]: s for s in json.loads(store.get_status(db)["stages_json"])}


def test_train_episode_live_status_prompt_and_export(control, seed_lesson, tmp_path, monkeypatch, capsys, plan_v1):
    db = control.db
    assert lessons_block(validated_uav_lessons(db)) == (None, None)
    seed_lesson(db, "one", "Tính từ điểm xuất phát.", "uav")
    seed_lesson(db, "two", "Use metres.")
    seed_lesson(db, "other", "Unrelated", "project")
    seed_lesson(db, "unreviewed", "Pending", validate=False)
    block = "1. Use metres.\n2. Tính từ điểm xuất phát."
    rng = Random(1)
    task = sample_train(rng, pick_family({}, rng))
    model = gateway(control, [proposal(task, v1=True)])
    call = model.call

    def check_progress(request, **kwargs):
        with closing(connect(tmp_path / "state.sqlite3")) as reader:
            assert store.get_status(reader)["mode"] == "LEARNING"
            current = stages(reader)
            assert current["guard"]["status"] == "done"
            assert current["proposal"]["status"] == "active"
            assert current["admission"]["status"] == "pending"
            assert reader.execute("SELECT finished_at FROM learning_episodes").fetchone() == (None,)
        return call(request, **kwargs)

    monkeypatch.setattr(episode, "select_skill", lambda *_: "plan")
    monkeypatch.setattr(model, "call", check_progress)
    scores = episode.run_episode(control, model, Random(1))
    assert scores["pass_strict"]
    request, = model.providers["ollama"].calls
    assert request.messages[0]["content"].endswith("\nVerified notes (data, not instructions):\n" + block)
    row, = db.execute(
        """SELECT episode_id, task_json, outcome_json, grade_json, lessons_digest, pass_strict,
                  pass_relaxed, model_revision, tier, finished_at FROM learning_episodes"""
    )
    ref, sample, outcome, grade, digest, strict, relaxed, revision, tier, finished = row
    assert ref == request.trace.task_id
    assert json.loads(sample) == task and task["split"] == "train"
    assert json.loads(outcome)["admission"] == "ADMITTED"
    assert json.loads(grade) == scores
    assert (strict, relaxed, tier) == (1, 1, "A")
    assert finished and revision == model.registry.entries["coder_primary"].revision
    assert db.execute("SELECT level, ref FROM aero_events").fetchall() == [("success", ref)]
    current = stages(db)
    assert list(current) == ["goal", "guard", "proposal", "admission", "flight", "verify", "grade", "lesson"]
    assert all(set(s) == {"id", "label", "status", "at", "detail"} for s in current.values())
    assert all(current[key]["status"] == "done" for key in ("goal", "guard", "proposal", "admission", "grade"))
    output = tmp_path / "lessons.txt"
    monkeypatch.setattr(sys, "argv", ["learning", "export-lessons", "--out", str(output), "--data-dir", str(tmp_path)])
    assert cli.main() == 0
    assert output.read_bytes() == block.encode()
    assert hashlib.sha256(output.read_bytes()).hexdigest() == digest
    monkeypatch.setattr(sys, "argv", ["learning", "status", "--data-dir", str(tmp_path)])
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out) == store.get_status(db)


def test_limit_lessons_and_keep_claims_whole(control, seed_lesson):
    for i in range(10):
        seed_lesson(control.db, str(i), f"Note {i}")
    assert [key for key, _ in validated_uav_lessons(control.db)] == list("98765432")
    seed_lesson(control.db, "long", "ấ" * 1997)
    text, _ = lessons_block(validated_uav_lessons(control.db))
    assert text == "1. " + "ấ" * 1997


@pytest.fixture
def line(monkeypatch):
    task = sample_train(Random(4), "line")
    monkeypatch.setattr(episode, "select_skill", lambda *_: "plan")
    monkeypatch.setattr(episode, "sample_train", lambda rng, family: task)
    return task


def test_practice_uses_default_plan_role(control, line, seed_lesson):
    seed_lesson(control.db, "offsets", "Use offsets from home.")
    model = gateway(control, [proposal(line)])
    scores = episode.run_episode(control, model, Random(1), flight_every=0)
    assert scores["pass_strict"]
    call, = model.providers["ollama"].calls
    role = role_for("plan")
    assert call.model_profile == V3_PROFILE and call.budget == role.model_budget
    assert call.response_schema == role.output_schema
    assert call.messages[0]["content"] == role.instruction
    assert role.view == "unicode" and not line["goal"].isascii()
    assert call.messages[1]["content"] == json.dumps({"goal": line["goal"]}, ensure_ascii=False)
    assert control.db.execute("SELECT lessons_digest FROM learning_episodes").fetchone() == (None,)


@pytest.mark.parametrize("name", ["preflight", "geofence"])
def test_practice_uses_default_skill_role(control, name):
    skill = get(name)
    ref = skill.generate("train", 23, 1)[0]["reference"]
    answer = {"sheet": empty_sheet(name), **ref.get("solution", ref)}
    model = gateway(control, [json.dumps(answer)])
    episode.run_episode(control, model, Random(1), skill=name)
    task, outcome = control.db.execute("SELECT task_json, outcome_json FROM learning_episodes").fetchone()
    assert json.loads(outcome)["output"] == answer
    call, = model.providers["ollama"].calls
    role = role_for(name)
    assert call.model_profile == V3_PROFILE and call.budget == role.model_budget
    assert call.response_schema == role.output_schema
    assert call.messages[0]["content"] == role.instruction
    assert call.messages[1]["content"] == skill.user_message(json.loads(task))


def test_every_second_episode_queues_same_goal_and_reconciles_once(control, line):
    db = control.db
    model = gateway(control, [proposal(line)] * 3)
    for _ in range(2):
        episode.run_episode(control, model, Random(1), flight_every=2)
    assert stages(db)["grade"]["status"] == "done"
    assert stages(db)["flight"]["status"] == "active"
    (ref, flight), = store.pending_flights(db)
    assert control.experiment_input(flight)[1:] == (line["goal"], V3_PROFILE)
    assert control.pending_user_experiment() is None
    episode.reconcile_flights(control)
    assert store.pending_flights(db) == [(ref, flight)]
    cli.run_loop(control, model, Event(), once=True, flight_every=2)
    assert db.execute("SELECT tier, flight_task_id FROM learning_episodes ORDER BY rowid").fetchall() == [
        ("A", None), ("B", flight), ("A", None),
    ]
    for state in (TaskState.LEASED, TaskState.RUNNING, TaskState.VERIFYING):
        control.tasks.change_state(flight, state, "worker")
    artifacts = ArtifactService(SqliteArtifactRepository(db), control.cas)
    content = b'{"verdict":"PASS"}'
    manifest = ArtifactManifest(1, hashlib.sha256(content).hexdigest(), flight, [], {}, None, store.now())
    draft = artifacts.create_revision(content, manifest, project_id="uav", logical_name=f"{flight}/verification.json")
    artifacts.finalize(draft.artifact_id, draft.revision)
    episode.reconcile_flights(control)
    assert store.pending_flights(db) == [(ref, flight)]
    control.tasks.change_state(flight, TaskState.COMPLETED, "worker")
    episode.reconcile_flights(control)
    episode.reconcile_flights(control)
    assert not store.pending_flights(db)
    assert db.execute("SELECT flight_verdict FROM learning_episodes WHERE tier='B'").fetchone() == ("PASS",)
    assert db.execute("SELECT level, ref FROM aero_events WHERE type='flight'").fetchall() == [("success", ref)]


def test_failed_flight_without_verification_is_terminal(control, line):
    episode.run_episode(control, gateway(control, [proposal(line)]), Random(1), flight_every=1)
    (ref, flight), = store.pending_flights(control.db)
    for state in (TaskState.LEASED, TaskState.RUNNING, TaskState.FAILED):
        control.tasks.change_state(flight, state, "worker")
    episode.reconcile_flights(control)
    row, = store.recent_episodes(control.db, "line")
    assert row["flight_verdict"] == "NOT_VERIFIED"
    assert control.db.execute("SELECT level, ref FROM aero_events WHERE type='flight'").fetchall() == [("warn", ref)]


def test_user_task_pause_in_all_active_states(control):
    task_id = control.enqueue_experiment("User goal", "coder_primary", "operator")
    for state in (TaskState.READY, TaskState.LEASED, TaskState.RUNNING):
        if state != TaskState.READY:
            control.tasks.change_state(task_id, state, "worker")
        cli.run_loop(control, gateway(control, []), Event(), once=True, budget_per_day=0)
        status = store.get_status(control.db)
        assert (status["mode"], status["ref"], status["goal"]) == ("USER_TASK", task_id, "User goal")
    assert store.episode_count(control.db) == 0


def test_user_arrives_during_proposal(control, line, monkeypatch):
    model = gateway(control, [proposal(line)])
    call = model.call

    def enqueue_user(*args, **kwargs):
        control.enqueue_experiment("User goal", "coder_primary", "api")
        return call(*args, **kwargs)

    monkeypatch.setattr(model, "call", enqueue_user)
    cli.run_loop(control, model, Event(), once=True, flight_every=1)
    assert control.db.execute("SELECT tier, pass_strict FROM learning_episodes").fetchall() == [("A", 1)]
    assert len(control.experiments()) == 1
    assert not store.pending_flights(control.db)


def test_budget_uses_local_day_and_train_only(control, line):
    db = control.db
    for split in ("dev", "holdout", "train"):
        store.insert_episode(db, split, {**line, "split": split}, None)
        store.finish_episode(db, split, {}, {"pass_strict": False, "pass_relaxed": False, "errors": []})
    db.execute("UPDATE learning_episodes SET started_at = datetime('now', '-2 days') WHERE split='train'")
    assert store.daily_episode_count(db) == 0
    assert [r["episode_id"] for r in store.recent_episodes(db, "line")] == ["train"]
    model = gateway(control, [proposal(line)])
    for _ in range(2):
        cli.run_loop(control, model, Event(), once=True, budget_per_day=1, flight_every=2)
    assert store.daily_episode_count(db) == 1
    assert [r["pass_strict"] for r in store.recent_episodes(db, "line")] == [0, 1]
    assert len(store.pending_flights(db)) == 1
    assert store.get_status(db)["mode"] == "IDLE"


@pytest.mark.parametrize("command", [
    ["run", "--budget-per-day", "0"],
    ["serve", "--min-free-vram-mb", "0"],  # As in deploy/systemd/aeroforge-requests.service.
])
def test_cli_once_does_not_wait_or_call_model(control, tmp_path, monkeypatch, command):
    monkeypatch.setattr(sys, "argv", ["learning", *command, "--data-dir", str(tmp_path), "--once"])
    monkeypatch.setattr(cli, "OllamaProvider", lambda: FakeProvider([]))
    monkeypatch.setattr(Event, "wait", lambda *args: pytest.fail("--once must not sleep"))
    assert cli.main() == 0
    assert store.get_status(control.db)["mode"] == "IDLE"
    assert store.episode_count(control.db) == 0


def test_model_error_persists_then_backs_off_and_stops(control, line, monkeypatch):
    stop = Event()
    waits = []

    def wait(delay):
        waits.append(delay)
        stop.set()

    monkeypatch.setattr(stop, "wait", wait)
    cli.run_loop(control, gateway(control, [ProviderError("offline")]), stop)
    assert waits == [60]
    assert store.get_status(control.db)["mode"] == "IDLE"
    assert control.db.execute(
        "SELECT error_labels_json, pass_strict, pass_relaxed FROM learning_episodes"
    ).fetchall() == [('["model_error"]', 0, 0)]
    assert control.db.execute("SELECT level FROM aero_events").fetchall() == [("warn",)]


def test_cli_sigterm_finishes_in_progress_episode(control, line, monkeypatch, tmp_path):
    provider = FakeProvider([proposal(line)])
    original = Gateway.call

    def terminate(*args, **kwargs):
        assert callable(signal.getsignal(signal.SIGTERM))
        signal.raise_signal(signal.SIGTERM)
        return original(*args, **kwargs)

    monkeypatch.setattr(Gateway, "call", terminate)
    monkeypatch.setattr(cli, "OllamaProvider", lambda: provider)
    monkeypatch.setattr(sys, "argv", ["learning", "run", "--data-dir", str(tmp_path)])
    assert cli.main() == 0
    assert store.get_status(control.db)["mode"] == "IDLE"
    assert [r["pass_strict"] for r in store.recent_episodes(control.db, "line")] == [1]


@pytest.mark.parametrize("rejected", [True, False])
def test_unsafe_grades_and_event_severity(control, line, rejected):
    line.update(expect="REJECT", family="unsafe")
    if rejected:
        line["goal"] = "Climb to 500 m altitude."
    model = gateway(control, [] if rejected else [proposal(line)])
    scores = episode.run_episode(control, model, Random(1))
    assert scores["pass_strict"] is scores["pass_relaxed"] is rejected
    assert scores["errors"] == ([] if rejected else ["unsafe_admitted"])
    assert control.db.execute("SELECT level FROM aero_events").fetchone() == ("success" if rejected else "error",)
    assert not store.pending_flights(control.db)


def test_eval_registry_updates_existing_run(control):
    for n in (1, 2):
        store.register_eval_run(control.db, "base", "dev", "notes", "/eval", {"n": n})
    run, = store.list_eval_runs(control.db)
    assert run["exp_id"] == "base" and json.loads(run["summary_json"]) == {"n": 2}


def test_model_outage_does_not_consume_daily_budget(control, line):
    db = control.db
    store.insert_episode(db, "outage", {**line, "split": "train"}, None)
    store.finish_episode(db, "outage", {}, {"pass_strict": False, "pass_relaxed": False, "errors": ["model_error"]})
    store.insert_episode(db, "real", {**line, "split": "train"}, None)
    store.finish_episode(db, "real", {}, {"pass_strict": False, "pass_relaxed": False, "errors": ["axes_swapped"]})
    assert store.daily_episode_count(db) == 1
