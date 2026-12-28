import json
import socket
import sqlite3
import subprocess
import time
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime
from http.client import HTTPResponse
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from typing import Any

import pytest

from aeroforge.api import aero, master
from aeroforge.api.server import ApiConfig, ApiHandler, ApiServer, UI_ROOT
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.tasks import TaskService
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository

MOCK = json.loads((UI_ROOT / "aero/mock/snapshot.json").read_bytes())


@pytest.fixture
def db() -> Iterator[sqlite3.Connection]:
    with closing(connect(":memory:")) as connection:
        migrate(connection)
        yield connection


# Fields the v2 contract allows to be null (docs/UAV_SKILLS.md section 4).
NULLABLE = {"safety", "ci95", "output", "flight_task_id", "error", "started_at", "finished_at", "request_id"}
# Skill-specific payloads whose shape is checked by the skill schemas, not by the snapshot contract.
FREE_FORM = {"input", "output", "by_suggested_skill"}


def assert_keys(actual: Any, expected: Any) -> None:
    if isinstance(expected, dict):
        assert expected.keys() <= actual.keys()
        for key, value in expected.items():
            if key in FREE_FORM or (actual[key] is None and key in NULLABLE):
                continue
            assert_keys(actual[key], value)
    elif isinstance(expected, list) and expected and isinstance(expected[0], dict):
        assert actual
        for item in actual:
            assert_keys(item, expected[0])


def test_empty_and_failed_probe(db: sqlite3.Connection, tmp_path: Path) -> None:
    def failed() -> aero.Row:
        raise TimeoutError("private")

    db.execute("PRAGMA query_only=ON")
    data = aero.snapshot(db, FileSystemCAS(tmp_path), tmp_path, system_probe=failed)
    assert data.keys() == MOCK.keys()
    assert data["schema"] == MOCK["schema"] == "aero.snapshot.v3"
    assert datetime.fromisoformat(data["generated_at"]).utcoffset() is not None
    assert data["activity"]["mode"] == "IDLE"
    assert data["last_flight"] is None
    assert not data["recent_events"]
    assert data["system"]["model"] == dict.fromkeys(MOCK["system"]["model"])
    assert data["system"]["ram"] == dict.fromkeys(MOCK["system"]["ram"])
    assert data["system"]["queue"] == {"ready": 0, "running": 0}
    assert all(unit["state"] is None for unit in data["system"]["services"])
    assert data["learning"]["episodes_total"] == 0


def test_seeded_snapshot(db: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AEROFORGE_LEARNER_BUDGET", "75")
    cas = FileSystemCAS(tmp_path)
    control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), cas)
    task = control.enqueue_experiment("Bay 12 m", "private", "learner")
    store.append_event(db, "info", "stage", "Đã bay", "private")
    db.execute("UPDATE tasks SET state='COMPLETED' WHERE id=?", (task,))
    db.execute("""INSERT INTO audit_events(task_id,from_state,to_state,actor)
                  VALUES (?, 'VERIFYING','COMPLETED','private')""", (task,))
    contract = {"inputs": {"takeoff_alt_m": 6, "waypoints": [{"north_m": 11, "east_m": 0}]}}
    check = {"name": "takeoff", "ok": True, "detail": "6 m"}
    for i, (name, contents) in enumerate({
        "contract.json": json.dumps(contract),
        "verification.json": json.dumps({"verdict": "PASS", "checks": [{**check, "approval_id": "private"}]}),
        "evidence/telemetry.jsonl": "\n".join(json.dumps({"t": t, "north": 1, "east": 0, "rel_alt": 6})
                                             for t in range(600)),
    }.items()):
        digest = cas.put(contents.encode()).name
        db.execute("INSERT INTO artifacts VALUES (?, ?, 'uav')", (i, f"{task}/{name}"))
        db.execute("INSERT INTO artifact_revisions VALUES (?,1,?,'digest','{}','FINALIZED')", (i, digest))

    def read() -> aero.Row:
        return aero.snapshot(db, cas, tmp_path, system_probe=lambda: MOCK["system"])

    assert read()["last_flight"]["reference"][1]["north"] == 11
    store.insert_episode(db, "ep", {
        "family": "line", "split": "train", "lang": "vi", "prompt": "private",
        "reference": {"waypoints": [{"north_m": 12, "east_m": 0}]},
    }, None)
    store.finish_episode(db, "ep", {}, {"pass_strict": True, "pass_relaxed": True, "errors": []}, task)
    store.set_status(db, "LEARNING", ref="ep", family="line", stage="grade", goal="Bay 12 m")
    db.execute("""INSERT INTO lesson_candidates VALUES
                  ('l1','CANDIDATE','Claim','[]','uav.line',0.5,'miner',1,'uav_ab')""")
    db.execute("INSERT INTO uav_lesson_meta VALUES ('l1','line','error',?,?,NULL,?,'plan')",
               (json.dumps(["ep"]), json.dumps({"target": {"A": 2, "B": 3, "n": 5}}), store.now()))
    metric = {"p": 0.8, "ci95": [0.6, 0.9], "k": 8}
    group = {"metrics": {"pass_strict": metric}}
    store.register_eval_run(db, "E1", "holdout", "baseline", str(tmp_path),
                            {"overall": group, "by_family": {"line": group}, "n": 10})
    (tmp_path / "E1").mkdir()
    (tmp_path / "E1/prereg.json").write_text(json.dumps({"repeats": 3, "prompt": "private"}))
    (tmp_path / "compare_x.json").write_text(json.dumps({
        "a": "E1", "b": "E2", "metric": "pass_strict", "delta": 0.1, "mcnemar_p": 0.2, "root": "private",
    }))
    db.execute(
        """INSERT INTO aero_requests (request_id, skill, text, input_json, fly, status, output_json, safety_json,
           summary, submitted_by, created_at, started_at, finished_at)
           VALUES ('r1', 'calc', 'How long?', '{}', 0, 'DONE', '{"answer": 2, "unit": "min"}',
                   '{"status": "N/A", "detail": ""}', '2 min', 'private', ?, ?, ?)""",
        (store.now(), store.now(), store.now()),
    )
    db.execute(
        """INSERT INTO aero_skill_proposals (id, title, domain, description, examples_json, source, status,
           skill_name, submitted_by, created_at, updated_at)
           VALUES ('p1', 'Battery thermal', 'safety', 'Check battery temp', '["5C"]', 'human', 'PROPOSED',
                   'battery_thermal', 'private', ?, ?)""",
        (store.now(), store.now()),
    )
    db.execute("PRAGMA query_only=ON")
    data = read()
    assert_keys(data, MOCK)
    assert data["requests"][0]["request_id"] == "r1" and "submitted_by" not in data["requests"][0]
    assert "private" not in json.dumps(data) and str(tmp_path) not in json.dumps(data)
    assert data["activity"]["task_id"] == "ep"
    assert [s["id"] for s in data["activity"]["stages"]] == list(store.new_stages())
    assert {e["type"]: e["level"] for e in data["recent_events"]} == {"stage": "info", "verdict": "success"}
    assert "skills" not in data["level"]
    plan = next(skill for skill in data["skills"] if skill["name"] == "plan")
    line, other = plan["families"][:2]
    assert (line["family"], line["source"], line["score"], line["train_count"]) == ("line", "holdout", 0.8, 1)
    assert other["source"] == "train_estimate"
    learning = data["learning"]
    assert learning["episodes_today"] == learning["episodes_total"] == learning["lessons"]["CANDIDATE"] == 1
    assert learning["budget_today"] == 75
    lesson, = learning["recent_lessons"]
    assert (lesson["gain"], lesson["evidence_episodes"]) == (0.2, 1)
    run, = data["research"]["experiments"]
    assert run["repeats"] == 3
    assert run["metrics"]["strict_fidelity"] == {"p": 0.8, "ci95": [0.6, 0.9]}
    assert data["research"]["comparisons"][0]["metric"] == "strict_fidelity"
    flight = data["last_flight"]
    assert flight["task_id"] == task[:7] and flight["checks"] == [check]
    assert len(flight["track"]) == 500 and flight["track"][-1]["t"] == 599
    assert [p["north"] for p in flight["reference"]] == [0, 12, 0]


def test_stale_and_user_task(db: sqlite3.Connection, tmp_path: Path) -> None:
    cas = FileSystemCAS(tmp_path)
    store.set_status(db, "LEARNING", ref="old")
    db.execute("UPDATE aero_status SET updated_at=datetime('now','-11 minutes')")
    assert aero.snapshot(db, cas, tmp_path, system_probe=dict)["activity"]["mode"] == "IDLE"
    control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), cas)
    task = control.enqueue_experiment("Hover", "private", "user")
    db.execute("UPDATE tasks SET state='RUNNING'")
    store.set_status(db, "LEARNING", ref="ep")
    result = aero.snapshot(db, cas, tmp_path, system_probe=dict)
    assert result["system"]["queue"]["running"] == 1
    activity = result["activity"]
    assert (activity["mode"], activity["goal"], activity["task_id"]) == ("USER_TASK", "Hover", task)


def request(config: ApiConfig, method: str, path: str) -> tuple[int, dict[str, str], Any]:
    server = ApiServer.__new__(ApiServer)
    server.config = config
    connection = Mock(spec=socket.socket)
    connection.makefile.return_value = BytesIO(f"{method} {path} HTTP/1.0\r\n\r\n".encode())
    outgoing = BytesIO()
    connection.sendall.side_effect = outgoing.write
    ApiHandler(connection, ("127.0.0.1", 0), server)
    outgoing.seek(0)
    connection.makefile.return_value = outgoing
    with HTTPResponse(connection) as response:
        response.begin()
        return response.status, dict(response.getheaders()), json.load(response)


def test_public_route(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = ApiConfig(tmp_path, "private")
    monkeypatch.setattr(aero, "system_probe", dict)
    with closing(connect(config.database)) as db:
        store.append_event(db, "warn", "stage", "Bearer private")
        store.set_status(db, "LEARNING", goal="read /tmp/private")
    status, headers, data = request(config, "GET", "/api/aero/snapshot")
    assert status == 200 and headers["Cache-Control"] == "no-store"
    assert "private" not in json.dumps(data)
    assert request(config, "GET", "/api/tasks")[0] == 401
    assert request(config, "POST", "/api/aero/snapshot")[0] == 401


def test_public_master(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = ApiConfig(tmp_path, "private")
    path = "/api/aero/master"
    status, headers, board = request(config, "GET", path)
    assert status == 200 and headers["Cache-Control"] == "no-store"
    assert board == json.loads((master.DIRECTORY / "scoreboard.v1.json").read_bytes())
    assert request(config, "POST", path)[0] == 401

    schema = "scoreboard.schema.v1.json"
    (tmp_path / schema).write_bytes((master.DIRECTORY / schema).read_bytes())
    monkeypatch.setattr(master, "DIRECTORY", tmp_path)
    file = tmp_path / "scoreboard.v1.json"
    for contents in (None, "{", '{"private": true}'):
        if contents is not None:
            file.write_text(contents)
        status, _, data = request(config, "GET", path)
        assert status == 503 and data == {"error": "Tạm thời chưa có bảng điểm Master."}
    assert request(config, "GET", "/api/aero/requests")[0] == 200
    file.write_text(json.dumps(board))
    assert request(config, "GET", path)[0] == 200


def test_cached_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Mock(return_value=10.0)
    monkeypatch.setattr(aero, "_cached", None)
    monkeypatch.setattr(time, "monotonic", clock)
    monkeypatch.setenv("AEROFORGE_OLLAMA_URL", "http://local/")
    get = Mock(return_value=BytesIO(json.dumps({"models": [
        {"name": "test", "digest": "0123456789", "size_vram": 2**30},
    ]}).encode()))
    monkeypatch.setattr(aero, "urlopen", get)
    run = Mock(side_effect=[
        Mock(stdout="0, 500, 600, 75"), Mock(stdout="active\n" * 5), TimeoutError(), OSError(),
    ])
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(aero, "_ram", Mock(side_effect=OSError))
    first = aero.system_probe()
    assert first["model"] == dict(name="test", digest="01234567", loaded=True, vram_gb=1)
    assert first["ram"] is None and first["gpus"][0]["util_percent"] == 75
    assert first["services"][-1] == {"name": "guard", "state": "active"}
    clock.return_value = 19.9
    assert aero.system_probe() == first
    get.assert_called_once_with("http://local/api/ps", timeout=2)
    clock.return_value = 20.0
    assert aero.system_probe()["gpus"] is None
    assert run.call_count == 4


def test_event_window(db: sqlite3.Connection, tmp_path: Path) -> None:
    cas = FileSystemCAS(tmp_path)
    control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), cas)
    task = control.enqueue_experiment("Hover", "private", "user")
    for i in range(31):
        db.execute("""INSERT INTO aero_events(at,level,type,text)
                      VALUES (?, 'info', 'stage', ?)""", (f"2026-02-10T10:00:{i:02}+07:00", str(i)))
    db.execute("UPDATE tasks SET state='FAILED'")
    db.execute("""INSERT INTO audit_events(task_id,from_state,to_state,actor,created_at)
                  VALUES (?, 'RUNNING', 'FAILED', 'private', '2026-02-10 03:00:29')""", (task,))
    events = aero.snapshot(db, cas, tmp_path, system_probe=dict)["recent_events"]
    assert len(events) == 31
    assert events[0]["text"] == "30" and events[-1]["text"] == "1"
    verdict, = [e for e in events if e["type"] == "verdict"]
    assert verdict["level"] == "warn" and "FAILED" in verdict["text"]
