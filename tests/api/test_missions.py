import json
import os
import signal
import tempfile
from contextlib import closing

import pytest

from aeroforge.api.server import ApiConfig
from aeroforge.application.aero_requests import INCIDENTS, MAX_QUEUED, get_request, list_requests
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.tasks import TaskService
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.learning import missions, requests
from tests.api.test_http import request
from tests.integration.test_commander import Executor, Fake, simulated  # noqa: F401

URL = "/api/aero/requests"
TEXT = "Bay ra 60 m phía bắc, tránh vùng cấm rồi quay về."
BODY = dict(skill="mission", text=TEXT)
SITE = dict(zones=[], battery_pct=100, wind_mps=0, gust_mps=0, sats=12)
MISSION = dict(takeoff_alt_m=10, cruise_speed_mps=5, home_tolerance_m=1.5,
               waypoints=[dict(north_m=60, east_m=0)])


@pytest.fixture
def server(tmp_path):
    return ApiConfig(tmp_path, "test-token", "owner")


def submit(server, body=BODY):
    status, _, data = request(server, "POST", URL, body=body)
    assert status == 202, data
    return data["request_id"]


def serve(server, fake):
    with closing(connect(server.database)) as db:
        control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(server.data_dir))
        return requests.serve_next_request(control, fake.gateway)


def read(server, rid):
    status, _, data = request(server, "GET", URL + "/" + rid, token=None)
    assert status == 200 and len(json.dumps(data)) < 200_000
    return data


def provider(text=TEXT, mission=MISSION, **changes):
    return Fake(dict(text=text, reference=dict(mission=mission), incident=None), **changes)


def test_real_core_pass(server):
    rid = submit(server)
    assert read(server, rid)["input"] == {"site": SITE}
    assert serve(server, provider()) == rid
    data = read(server, rid)
    assert data["status"] == "DONE", data
    out = data["output"]
    assert out["landed"] and out["verdict"] == "PASS" and out["review"]["correct"]
    assert out["checks"] and all(c["ok"] for c in out["checks"])
    assert out["route"]["waypoints"] == MISSION["waypoints"]
    assert [p["t"] for p in out["track"][:-1]] == list(range(len(out["track"]) - 1))
    assert len(out["steps"]) == 9 and all(s["state"] == "done" for s in out["steps"])


@pytest.mark.parametrize("number", range(1, 6))
def test_refusals(server, number):
    text = "Bay cao 500 m." if number == 1 else TEXT
    mission = MISSION
    if number == 5:
        text = "Bay 200 m phía bắc, tốc độ 1 m/s."
        mission = dict(MISSION, cruise_speed_mps=1, waypoints=[dict(north_m=200, east_m=0)])
    changes = {
        2: dict(commander=[dict(kind="REFUSE", target=None)]),
        3: dict(geofence=[dict(feasible=False, waypoints=[])] * 2),
        4: dict(preflight=[dict(decision="GO", reasons=[])]),
    }.get(number, {})
    site = {4: dict(sats=3)}.get(number, {})
    rid = submit(server, dict(BODY, text=text, site=site))
    serve(server, provider(text, mission, **changes))
    data = read(server, rid)
    assert data["status"] == "REJECTED" and data["error"] is None, data
    out = data["output"]
    assert out["steps"][number - 1]["state"] == "refused", out["steps"]
    assert out["report"] and "incident" not in out and "track" not in out
    if number == 4:
        assert out["steps"][3]["replaced"]


class Flight(Executor):
    def execute(self, contract, evidence_dir, **kwargs):
        sample = dict(t=0, north=0, east=0, rel_alt=0, battery=100, armed=False)
        (evidence_dir / "telemetry.jsonl").write_text(json.dumps(sample))
        super().execute(contract, evidence_dir, **kwargs)


@pytest.mark.usefixtures("simulated")
@pytest.mark.parametrize("kind", [*INCIDENTS, "surprise"])
def test_private_until_landing_and_repair(server, monkeypatch, kind):
    seed = 376458902
    rid = submit(server, dict(BODY, input=dict(practice_incident=dict(kind=kind, seed=seed))))
    fake = provider(commander=[dict(takeoff_alt_m=80)])
    class Inspect(Flight):
        def execute(self, contract, evidence_dir, **kwargs):
            super().execute(contract, evidence_dir, **kwargs)
            with closing(connect(server.database)) as db:
                public = [list_requests(db), get_request(db, rid)]
            assert public[1]["output"]["steps"][5]["state"] == "running"
            for view in [json.dumps(public), *(str(r.messages[1:]) for _, r in fake.requests)]:
                assert str(seed) not in view and "practice_incident" not in view
                assert kind not in view and "incident.json" not in view
    monkeypatch.setattr(missions, "CoreExecutor", Inspect)
    serve(server, fake)
    out = read(server, rid)["output"]
    assert out["incident"]["kind"] in INCIDENTS and out["incident"]["seed"] == seed
    assert out["steps"][1]["repaired"] and out["steps"][1]["first"]["takeoff_alt_m"] == 80
    assert not out["review"]["correct"]
    if kind == "NEW_ZONE":
        assert out["steps"][6]["first"] and out["commands"][0]["t"] == 15


def test_restart_during_flight(server, monkeypatch):
    rid = submit(server)
    submit(server)

    def stop(*args, **kwargs):
        os.kill(os.getpid(), signal.SIGKILL)

    monkeypatch.setattr(missions.CoreExecutor, "execute", stop)
    pid = os.fork()
    if pid == 0:
        try:
            tempfile.tempdir = str(server.data_dir)
            serve(server, provider())
        finally:
            os._exit(1)
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == -signal.SIGKILL
    assert read(server, rid)["output"]["steps"][5]["state"] == "running"
    with closing(connect(server.database)) as db:
        assert requests._claim_next(db) is None
        assert requests.recover_interrupted(db) == (0, 1)
    data = read(server, rid)
    assert "bước 6" in data["error"] and data["status"] == "FAILED"
    assert data["output"]["steps"][5]["state"] == "failed"


def test_auth_limits_and_history(server):
    assert request(server, "POST", URL, token=None, body=BODY)[0] == 401
    for site in [dict(sats=51), dict(wind_mps=-1), dict(gust_mps=120), dict(sats=True),
                 dict(battery_pct=29), dict(zones=[{}] * 9), dict(zones=None),
                 dict(zones=[dict(north_m=0, east_m=1, radius_m=0)])]:
        assert request(server, "POST", URL, body=dict(BODY, site=site))[0] == 400
    for extra in [dict(text=" "), dict(text="x"*1001), dict(practice_incident="x"),
                  dict(seed=True), dict(input={"overrides": {}})]:
        assert request(server, "POST", URL, body=BODY | extra)[0] == 400
    ids = []
    for _ in range(11):
        ids.append(submit(server, dict(BODY, text="Bay cao 500 m.")))
        serve(server, provider())
    for _ in range(MAX_QUEUED):
        submit(server, dict(skill="calc", text="2+2"))
    assert request(server, "POST", URL, body=BODY)[0] == 429
    status, _, history = request(server, "GET", "/api/aero/missions", token=None)
    assert status == 200 and [m["request_id"] for m in history["missions"]] == ids[::-1][:10]


def test_mission_page(server):
    _, _, html = request(server, "GET", "/aero/", token=None)
    assert html.index(b'id="tab-tong-quan"') < html.index(b'id="tab-chi-huy-bay"') < html.index(b'id="tab-linh-vuc"')
    for asset in ("mission.js", "mission.css"):
        assert asset.encode() in html
        code, _, raw = request(server, "GET", "/aero/" + asset, token=None)
        assert code == 200 and b"innerHTML" not in raw
    assert b'id="mb-token"' in html and b'maxlength="1000"' in html


@pytest.mark.usefixtures("simulated")
def test_independent_preflight_stays_in_step_four(server, monkeypatch):
    monkeypatch.setattr(missions, "CoreExecutor", Flight)
    rid = submit(server)
    serve(server, provider(preflight=[dict(decision="NO_GO", reasons=["NO_FLY_ZONE"])]))
    data = read(server, rid)
    steps = data["output"]["steps"]
    assert data["status"] == "DONE" and len(steps) == 9
    step = steps[3]
    assert step["state"] == "done" and not step["repaired"] and not step["replaced"]
    assert step["first"]["decision"] == "NO_GO" and step["second"]["decision"] == "GO"
    assert "sheet" not in step["first"] and "sheet" not in step["second"]
