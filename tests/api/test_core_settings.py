import sqlite3
from contextlib import closing

import pytest

from aeroforge.api.server import ApiConfig
from aeroforge.application.aero_requests import MAX_QUEUED
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.tasks import TaskService
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.learning.requests import serve_next_request
from tests.api.test_http import request as http

ROOT = "/api/aero/core/params"


@pytest.fixture
def config(tmp_path):
    return ApiConfig(tmp_path, "private", "operator")


def request(config, path="", body=None, *, auth=False):
    method = "GET" if body is None else "POST"
    url = path if path.startswith("/api/") else ROOT + path
    status, _, result = http(config, method, url, token="private" if auth else None, body=body)
    return status, result


def test_settings_page(config):
    status, headers, page = http(config, "GET", "/aero/", token=None)
    assert status == 200 and headers["Content-Security-Policy"] == "default-src 'self'"
    html = page.decode()
    assert html.index('id="tab-ky-nang"') < html.index('id="tab-cau-hinh"') < html.index('id="tab-master"')
    for text in ("Cấu hình máy bay", "Không kết nối máy bay thật", "Kiểm tra", "Bay thử trong mô phỏng",
                 "Lưu bộ này", "Về mặc định", "Tìm gió, pin, mất sóng"):
        assert text in html
    for asset in ("aero.js", "core-settings.js", "core-settings.css"):
        assert asset in html
        status, _, data = http(config, "GET", "/aero/" + asset, token=None)
        assert status == 200
        if asset == "core-settings.js":
            assert ROOT.encode() in data and b"innerHTML" not in data
            assert b'role: "switch"' in data and b'type: "range"' in data


def test_catalog_check_and_limits(config):
    status, catalog = request(config)
    assert status == 200 and catalog["release_id"].startswith("core.k")
    assert len(catalog["groups"]) == 9
    for spec in catalog["vehicles"]:
        valid = {"vehicle": spec["id"], "overrides": {"GF_ENABLE": False}}
        assert request(config, "/check", valid) == (200, {"errors": [], "warnings": []})
    for path in ("/check", "/try", "/sets"):
        assert request(config, path, {"overrides": {"x": "a" * 16384}}, auth=True)[0] == 413
        assert request(config, path, {"overrides": []}, auth=True)[0] == 400
    assert request(config, "/try", valid)[0] == 401
    assert request(config, "/sets", valid)[0] == 401
    assert request(config, "/sets")[0] == 401


@pytest.mark.parametrize("changes,code", [
    ({"GF_ENABLE": "false"}, "wrong_type"),
    ({"ARM_MIN_SATS": []}, "wrong_type"),
    ({"<x>": 1}, "unknown_param"),
    ({"FS_LINK_ACTION": "NONE"}, "FS_LINK_REQUIRED"),
    ({"BAT_LOW_PCT": 30}, "BAT_ARM_ORDER"),
])
def test_refuse_before_queue(config, changes, code):
    body = {"overrides": changes}
    status, report = request(config, "/check", body)
    assert status == 200
    issue, = report["errors"]
    assert issue["id"] == code and issue["msg_vi"] and set(changes) <= set(issue["params"])
    assert request(config, "/try", body, auth=True) == (400, report)
    with closing(connect(config.database)) as db:
        assert not db.execute("SELECT 1 FROM aero_requests").fetchall()


def test_queue_is_shared(config):
    for _ in range(MAX_QUEUED):
        assert request(config, "/api/aero/requests", {"skill": "calc", "text": "2 + 2"}, auth=True)[0] == 202
    assert request(config, "/try", {"overrides": {}}, auth=True)[0] == 429


def test_pair_and_append_only_sets(config):
    body = {"vehicle": "quad_x_2kg", "overrides": {"NAV_CLIMB_MPS": 2, "BAT_LOW_PCT": 18}}
    status, queued = request(config, "/try", body, auth=True)
    assert status == 202
    saved = {"name": "Bộ <thử>", **body}
    assert not request(config, "/sets", saved, auth=True)[1]["tested"]
    with closing(connect(config.database)) as db:
        control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(config.data_dir))
        assert serve_next_request(control, None) == queued["request_id"]
        assert not db.execute("SELECT 1 FROM tasks").fetchall()
        for sql in ("UPDATE core_param_sets SET name='changed'", "DELETE FROM core_param_sets"):
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.execute(sql)

    status, item = request(config, "/api/aero/requests/" + queued["request_id"])
    assert status == 200 and item["status"] == "DONE"
    result = item["output"]
    assert result["passed"]
    assert result["trial"]["path"] != result["default"]["path"]
    for flight in [result["default"], result["trial"]]:
        assert flight["messages"][-1]["id"] == "MODE_DISARMED"
        assert flight["landed_at_home"] and flight["energy_wh"] > 0
        assert min(flight[k] for k in ("max_deviation_m", "corner_overshoot_m", "landing_error_m")) >= 0

    saved["overrides"] = dict(reversed(body["overrides"].items()))
    status, tested = request(config, "/sets", saved, auth=True)
    assert status == 201 and tested["tested"] and tested["digest"] == result["digest"]
    assert tested["saved_by"] == "operator" and tested["saved_at"]
    assert tested["last_trial"]["output"] == result
    assert request(config, "/sets", saved | {"tested": True}, auth=True)[0] == 400
    for change in ({"overrides": {}}, {"vehicle": "hexa_x_8kg"}, {"link_loss": True}):
        assert not request(config, "/sets", saved | change, auth=True)[1]["tested"]
    sets = request(config, "/sets", auth=True)[1]["sets"]
    assert [s["tested"] for s in sets] == [False, False, False, True, False]


def test_failed_pair_cannot_certify(config):
    body = {"overrides": {"ARM_MIN_SATS": 40}}
    _, queued = request(config, "/try", body, auth=True)
    with closing(connect(config.database)) as db:
        control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(config.data_dir))
        assert serve_next_request(control, None) == queued["request_id"]
    _, saved = request(config, "/sets", body | {"name": "Kiểm tra"}, auth=True)
    assert not saved["tested"]
    assert saved["last_trial"]["output"]["trial"]["messages"][0]["id"] == "ARM_MIN_SATS"
