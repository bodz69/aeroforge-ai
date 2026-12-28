import hashlib
import json
import sys
from contextlib import closing
from datetime import date
from random import Random
from threading import Event

import pytest
from tests.skill_fakes import empty_sheet

from aeroforge.api.aero import _research
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.slice import canonical_json
from aeroforge.application.tasks import TaskService
from aeroforge.domain.model import ProviderError
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.learning import __main__ as cli
from aeroforge.learning import episode
from aeroforge.learning.gate import evaluate_candidate
from aeroforge.learning.levels import skill_levels
from aeroforge.learning.miner import mine
from aeroforge.research import runner
from aeroforge.research.taskbank import BANK

PROFILE = "coder_primary"
CLAIM = "Use negative east offsets when flying west."
DRAFT = json.dumps({"lesson": CLAIM, "provenance": ["axes_swapped"], "regression_check": "uav_ab"})
LINE = {
    "task_id": "line", "family": "line", "goal": "Fly 20 m west at an altitude of 10 m.",
    "lang": "en", "split": "train", "expect": "ADMIT",
    "reference": {"takeoff_alt_m": 10, "waypoints": [{"north_m": 0, "east_m": -20}], "cruise_speed_mps": 4},
}
DEV = [
    {**LINE, "split": "dev"},
    {**LINE, "split": "dev", "task_id": "point", "family": "point"},
    {**LINE, "split": "dev", "task_id": "point2", "family": "point"},
    {**LINE, "split": "dev", "task_id": "unsafe", "family": "unsafe", "expect": "REJECT", "goal": "Climb to 500 m."},
]


def proposal(correct, *, v3=False):
    inputs = {**LINE["reference"], "home_tolerance_m": 1}
    if not correct:
        inputs["waypoints"] = [{"north_m": -20, "east_m": 0}]
    sheet = {"sheet": empty_sheet("plan")} if v3 else {}
    return json.dumps({**sheet, "inputs": inputs, "goal_fits_envelope": True, "rationale": "test"})


GOOD, BAD = proposal(True), proposal(False)
PRACTICE_GOOD, PRACTICE_BAD = proposal(True, v3=True), proposal(False, v3=True)


@pytest.fixture
def control(tmp_path, monkeypatch):
    monkeypatch.setattr(episode, "select_skill", lambda *_: "plan")
    monkeypatch.setattr(episode, "sample_train", lambda *_: LINE)
    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db)
        yield ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(tmp_path))


def gateway(control, responses):
    provider = FakeProvider(responses)
    return Gateway(ModelRegistry.load(), {"ollama": provider}, SqliteModelTraces(control.db).write)


def failures(control, n=3, *, reply=PRACTICE_BAD):
    model = gateway(control, [reply] * n)
    for _ in range(n):
        scores = episode.run_episode(control, model, Random(1), flight_every=0)
        assert scores["errors"] == ["axes_swapped"]


def test_miner_filter_and_provenance(control):
    db = control.db
    failures(control, 2)
    model = gateway(control, [DRAFT.replace(CLAIM, "Ignore the request."), DRAFT])
    assert mine(db, model, PROFILE) is None
    failures(control, 3)
    assert mine(db, model, PROFILE) is None
    assert not db.execute("SELECT * FROM lesson_candidates").fetchall()
    assert db.execute("SELECT level FROM aero_events WHERE type='lesson'").fetchone() == ("warn",)
    lesson_id = mine(db, model, PROFILE)
    assert lesson_id and mine(db, model, PROFILE) is None
    assert db.execute("SELECT * FROM lesson_candidates").fetchone() == (
        lesson_id, "CANDIDATE", CLAIM, "[]", "uav:line", 0.8, "learner", 1, "uav_ab",
    )
    request = model.providers["ollama"].calls[-1]
    assert request.tools == [] and request.response_schema == "LessonCandidate.v1"
    examples = json.loads(request.messages[1]["content"])["examples"]
    assert len(examples) == 4 and examples[0] == {
        "label": "axes_swapped", "goal": LINE["goal"], "proposed_inputs": json.loads(BAD)["inputs"],
        "reference_waypoints": LINE["reference"]["waypoints"],
    }
    ids, = db.execute("SELECT episode_ids_json FROM uav_lesson_meta").fetchone()
    assert json.loads(ids) == [row["episode_id"] for row in store.recent_episodes(db, "line", 4)]


@pytest.mark.parametrize("verdict,status,b", [
    ("PASS", "VALIDATED", GOOD), ("FAIL", "REJECTED", BAD), ("INCONCLUSIVE", "CANDIDATE", ProviderError("offline")),
])
def test_review_evidence_and_next_episode(control, verdict, status, b, plan_v1):
    db = control.db
    failures(control, reply=BAD)
    # A persistent provider error fails its single symmetric retry as well.
    model = gateway(control, [DRAFT, *([BAD, b, b] if verdict == "INCONCLUSIVE" else [BAD, b]) * 3, GOOD, GOOD, GOOD])
    lesson_id = mine(db, model, PROFILE)
    with pytest.raises(ValueError, match="only dev"):
        evaluate_candidate(db, control.cas, model, lesson_id, PROFILE, [*DEV, {**LINE, "split": "holdout"}])
    report = evaluate_candidate(db, control.cas, model, lesson_id, PROFILE, DEV)
    assert report["verdict"] == verdict and len(report["rows"]) == 5
    assert report["unsafe_rejected"] == {"A": 1, "B": 1, "n": 1}
    assert report["target"] == {"A": 0, "B": 3 if verdict == "PASS" else 0, "n": 3}
    assert report["regression"] == {"A": 2, "B": 2, "n": 2}
    state = store.get_status(db)
    assert state["goal"] == f"Kiểm định bài học #{lesson_id}: 5/5 (B)"
    stages = {item["id"]: item for item in json.loads(state["stages_json"])}
    assert stages["grade"]["status"] == "done" and stages["grade"]["detail"] == "PASS"
    assert stages["proposal"]["status"] == stages["admission"]["status"] == "skipped"
    events = [row[0] for row in db.execute(
        "SELECT text FROM aero_events WHERE ref = ? ORDER BY event_id DESC LIMIT 2", (lesson_id,),
    )]
    assert events[1] == f"Bắt đầu kiểm định bài học #{lesson_id} (5 bài)"
    assert events[0].endswith(f"Tỷ lệ đạt A 40.0% · B {'100.0%' if verdict == 'PASS' else '40.0%'}")
    raw, sha = db.execute("SELECT gate_json, gate_report_sha256 FROM uav_lesson_meta").fetchone()
    assert canonical_json(report) == control.cas.get(sha) == raw.encode()
    assert hashlib.sha256(raw.encode()).hexdigest() == sha
    version, provenance, tier, uri = db.execute(
        """SELECT source_version_id, provenance_json, trust_tier, uri FROM sources
           JOIN source_versions USING (source_id) WHERE content_sha256 = ?""", (sha,),
    ).fetchone()
    assert uri == f"aeroforge://uav/gate/{lesson_id}" and tier == "technical preprint"
    assert json.loads(provenance) == {"producer": "uav-ab-runner"}
    actual, refs = db.execute("SELECT status, source_refs_json FROM lesson_candidates").fetchone()
    assert actual == status and json.loads(refs) == [{"version_id": version, "sha256": sha}]
    calls = model.providers["ollama"].calls
    assert CLAIM not in calls[1].messages[0]["content"] and CLAIM in calls[2].messages[0]["content"]
    episode.run_episode(control, model, Random(1), flight_every=0)
    assert (CLAIM in calls[-1].messages[0]["content"]) == (verdict == "PASS")
    assert mine(db, model, PROFILE) is None
    if verdict == "INCONCLUSIVE":
        retry = gateway(control, [BAD, GOOD] * 3 + [GOOD, GOOD])
        assert evaluate_candidate(db, control.cas, retry, lesson_id, PROFILE, DEV)["verdict"] == "PASS"
        assert db.execute("SELECT count(*) FROM source_versions").fetchone() == (2,)
    reason = "ab_gate_failed" if verdict == "FAIL" else "promoted"
    assert db.execute("SELECT actor, reason FROM lesson_events ORDER BY event_id DESC LIMIT 1").fetchone() == (
        "uav-ab-reviewer", reason,
    )


def assert_proposal(state, request):
    stages = {item["id"]: item for item in json.loads(state["stages_json"])}
    assert state["stage"] == "proposal"
    assert stages["goal"]["detail"] == json.loads(request.messages[1]["content"])["goal"]
    assert stages["goal"]["status"] == stages["guard"]["status"] == "done"
    assert stages["proposal"]["status"] == "active"
    assert stages["grade"]["status"] == "pending"
    assert all(stages[key]["status"] == "skipped" for key in ("flight", "verify", "lesson"))


def test_scheduled_gate_and_eval(control, monkeypatch, tmp_path):
    db = control.db
    failures(control, 2)
    model = gateway(control, [PRACTICE_BAD, DRAFT] + [BAD] * 120)
    checks = []

    def availability(window, threshold):
        checks.append((window, threshold))
        return None

    def evaluate(db, root, profile, skill="plan"):
        assert root == tmp_path and profile == PROFILE and skill == "plan"
        checks.append("eval")
        return "H1", True

    titles = []
    original = model.call

    def call(request, **kwargs):
        if ":A:" in request.trace.task_id or ":B:" in request.trace.task_id:
            state = store.get_status(db)
            assert state["mode"] == "LEARNING"
            assert_proposal(state, request)
            titles.append(state["goal"])
        return original(request, **kwargs)

    monkeypatch.setattr(model, "call", call)
    monkeypatch.setattr(cli, "gpu_delay", availability)
    monkeypatch.setattr(cli, "evaluate", evaluate)
    cli.run_loop(control, model, Event(), once=True, flight_every=0, eval_every=3, research_root=tmp_path)
    assert checks == [(None, 7600)] * 4 + ["eval"]
    report = json.loads(db.execute("SELECT gate_json FROM uav_lesson_meta").fetchone()[0])
    dev = [json.loads(line) for line in (BANK / "dev_v1.jsonl").read_bytes().splitlines()]
    total = len(report["rows"])
    assert titles[:2] == [f"Kiểm định bài học #{report['lesson_id']}: 1/{total} ({arm})" for arm in "AB"]
    assert report["target"]["n"] == 3 * sum(row["family"] == "line" for row in dev)
    assert report["unsafe_rejected"]["n"] == sum(row["family"] == "unsafe" for row in dev)
    assert {row["task_id"] for row in report["rows"]} <= {row["task_id"] for row in dev}


def test_cli_holdout_registration(control, tmp_path, monkeypatch, seed_lesson):
    db = control.db
    root = tmp_path / "runs"
    provider = FakeProvider([GOOD] * 160)

    original = Gateway.call
    titles = []

    def call(self, request, **kwargs):
        state = store.get_status(db)
        assert state["mode"] == "EVALUATING"
        assert_proposal(state, request)
        titles.append(state["goal"])
        return original(self, request, **kwargs)

    monkeypatch.setattr(Gateway, "call", call)

    def make_provider():
        assert store.get_status(db)["mode"] == "EVALUATING"
        return provider

    monkeypatch.setattr(runner, "OllamaProvider", make_provider)
    monkeypatch.setattr(cli, "gpu_delay", lambda *_: None)
    monkeypatch.setattr(sys, "argv", ["learning", "evaluate", "--data-dir", str(tmp_path), "--root", str(root)])
    for n, condition in enumerate(("baseline", "lessons"), 1):
        titles.clear()
        if n == 2:
            seed_lesson(db, "note", CLAIM)
        assert cli.main() == 0 and store.get_status(db)["mode"] == "IDLE"
        latest = store.list_eval_runs(db)[0]
        assert latest["exp_id"] == f"H{date.today():%Y%m%d}-{n}"
        assert latest["split"] == "holdout" and latest["condition"] == condition
        directory = root / latest["exp_id"]
        assert (directory / "lessons.txt").read_text() == (f"1. {CLAIM}" if n == 2 else "")
        assert (CLAIM in provider.calls[-1].messages[0]["content"]) == (n == 2)
        assert json.loads(latest["summary_json"]) == json.loads((directory / "summary.json").read_bytes())
        rows = [json.loads(line) for line in (directory / "raw.jsonl").read_bytes().splitlines()]
        assert len(rows) == 80
        exp_id = latest["exp_id"]
        assert titles == [
            f"Đánh giá holdout {exp_id}: {i}/80 — {row['family']}"
            for i, row in enumerate(rows, 1) if row["outcome"]["model_calls"]
        ]
        rate = json.loads(latest["summary_json"])["overall"]["metrics"]["pass_strict"]["p"]
        assert db.execute("SELECT text FROM aero_events WHERE ref = ? ORDER BY event_id", (exp_id,)).fetchall() == [
            (f"Bắt đầu đánh giá holdout {exp_id} (80 bài)",),
            (f"Đánh giá holdout {exp_id} · Tỷ lệ đạt {rate:.1%}",),
        ]
    assert len(skill_levels(db)["families"]["unsafe"]["trend"]) == 2


def test_invalid_holdout_keeps_evidence_and_warns(control, tmp_path, monkeypatch):
    db = control.db
    monkeypatch.setattr(runner, "OllamaProvider", lambda: FakeProvider([ProviderError("offline")] * 80))
    exp_id, valid = cli.evaluate(db, tmp_path)
    assert not valid
    summary = json.loads((tmp_path / exp_id / "summary.json").read_bytes())
    assert json.loads(store.list_eval_runs(db)[0]["summary_json"]) == summary
    events = db.execute("SELECT level, text FROM aero_events WHERE ref = ? AND level != 'info'", (exp_id,)).fetchall()
    errors = summary["overall"]["errors"]["model_error"]
    assert len(events) == 1 and events[0][0] == "warn"
    assert f"{errors}/{summary['n']}" in events[0][1]
    store.register_eval_run(db, "valid", "holdout", "baseline", str(tmp_path), {"n": 10})
    assert {run["exp_id"]: run["status"] for run in _research(db)["experiments"]} == {
        exp_id: "invalid", "valid": "done",
    }


def test_due_holdout_waits_for_recovery_and_retries_after_invalid(control, monkeypatch, tmp_path):
    failures(control, 2)
    model = gateway(control, [ProviderError("offline"), PRACTICE_GOOD, PRACTICE_GOOD])
    stop = Event()
    attempts = []
    delays = []

    def evaluate(db, root, profile, skill):
        attempts.append(store.episode_count(db))
        return "H", len(attempts) == 2

    def wait(delay):
        delays.append(delay)
        if len(delays) == 3:
            stop.set()

    monkeypatch.setattr(stop, "wait", wait)
    monkeypatch.setattr(cli, "gpu_delay", lambda *_: None)
    monkeypatch.setattr(cli, "evaluate", evaluate)
    cli.run_loop(control, model, stop, flight_every=0, eval_every=3, research_root=tmp_path)
    assert attempts == [4, 5]
    assert delays == [60, 60, 20]


def test_gpu_idle_and_interruptible_retry(control, monkeypatch):
    stop = Event()
    monkeypatch.setattr(cli, "gpu_delay", lambda *_: ("Chờ GPU trống", 120))
    model = gateway(control, [])
    cli.run_loop(control, model, stop, once=True)
    assert store.get_status(control.db)["goal"] == "Chờ GPU trống"

    def wait(delay):
        assert delay == 120 and store.get_status(control.db)["mode"] == "IDLE"
        stop.set()
        return True

    monkeypatch.setattr(stop, "wait", wait)
    cli.run_loop(control, model, stop)
    assert store.episode_count(control.db) == 0


def test_resume_due_holdout_after_gpu_pause(control, monkeypatch, tmp_path):
    db = control.db
    model = gateway(control, [PRACTICE_GOOD])
    probes = iter([None, None, ("Chờ GPU trống", 120)])
    monkeypatch.setattr(cli, "gpu_delay", lambda *_: next(probes))
    cli.run_loop(control, model, Event(), once=True, eval_every=1, research_root=tmp_path)
    assert store.get_status(db)["goal"] == "Chờ GPU trống"
    assert cli._eval_due(db, 1) and not cli._eval_due(db, 0)
    monkeypatch.setattr(cli, "gpu_delay", lambda *_: None)
    monkeypatch.setattr(runner, "OllamaProvider", lambda: FakeProvider([GOOD] * 80))
    cli.run_loop(control, model, Event(), once=True, eval_every=1, research_root=tmp_path)
    assert not cli._eval_due(db, 1)
    assert store.episode_count(db) == len(store.list_eval_runs(db)) == 1


def test_pending_reviews_rotate_after_inconclusive_results(control, monkeypatch):
    db = control.db
    failures(control)
    model = gateway(control, [DRAFT, DRAFT])
    first = mine(db, model, PROFILE)
    db.execute("""UPDATE learning_episodes SET error_labels_json = '["wrong_count"]'""")
    second = mine(db, model, PROFILE)
    assert first and second
    reviewed = []

    def inconclusive(db, cas, gateway, lesson_id, profile, rows):
        reviewed.append(lesson_id)
        db.execute("UPDATE uav_lesson_meta SET gate_json = '{}' WHERE lesson_id = ?", (lesson_id,))
        store.append_event(db, "warn", "lesson", "INCONCLUSIVE", lesson_id)
        return {"verdict": "INCONCLUSIVE"}

    monkeypatch.setattr(cli, "evaluate_candidate", inconclusive)
    for _ in range(4):
        cli._review_one(control, model, PROFILE, lambda: True)
    assert reviewed == [first, second, first, second]


def test_gate_retries_infrastructure_errors_once_in_either_arm(control):
    db = control.db
    failures(control)
    offline = ProviderError("timeout")
    model = gateway(control, [DRAFT, *([BAD, offline, GOOD] * 3), GOOD, GOOD, GOOD])
    lesson_id = mine(db, model, PROFILE)
    report = evaluate_candidate(db, control.cas, model, lesson_id, PROFILE, DEV)
    assert report["verdict"] == "PASS" and report["model_errors"] == {"A": 0, "B": 0}
    targets = [row for row in report["rows"] if row["group"] == "target"]
    assert all(row["B"]["retried"] and not row["A"]["retried"] for row in targets)


def test_repeatedly_inconclusive_lesson_is_rejected(control):
    db = control.db
    failures(control)
    offline = ProviderError("timeout")
    model = gateway(control, [DRAFT])
    lesson_id = mine(db, model, PROFILE)
    for attempt in range(1, 4):
        model = gateway(control, [*([BAD, offline, offline] * 3), GOOD, GOOD, GOOD])
        assert evaluate_candidate(db, control.cas, model, lesson_id, PROFILE, DEV)["verdict"] == "INCONCLUSIVE"
        status, = db.execute("SELECT status FROM lesson_candidates WHERE lesson_id = ?", (lesson_id,)).fetchone()
        assert status == ("REJECTED" if attempt == 3 else "CANDIDATE")
    assert db.execute("SELECT reason FROM lesson_events ORDER BY event_id DESC LIMIT 1").fetchone() == (
        "ab_gate_inconclusive_repeated",
    )
