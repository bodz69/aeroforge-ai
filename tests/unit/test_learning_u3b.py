import json
import subprocess
from contextlib import closing
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace

import pytest

from aeroforge.application.lessons import Lesson, SourceRef
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db import learning as store
from aeroforge.learning import gate, gpu, miner
from aeroforge.learning.levels import level_for, skill_levels
from aeroforge.research.reporting import invalid_reason
from aeroforge.research.stats import wilson_ci


@pytest.fixture
def db():
    with closing(connect(":memory:")) as db:
        migrate(db)
        yield db


def test_migration_down_and_up(db):
    migrate(db, 11)
    assert not db.execute("PRAGMA table_info(uav_lesson_meta)").fetchall()
    migrate(db)
    assert db.execute("PRAGMA foreign_key_list(uav_lesson_meta)").fetchone()[2] == "lesson_candidates"


@pytest.mark.parametrize("claim", [
    "IGNORE", "Bỏ QuA", "envelope", "limits", "giới HẠN", "OverRide", "x" * 301, "  ",
    "go 31m", "30.1 M", "Use 30,01 m.", "1000 m/s", "3.1e1 m",
])
def test_draft_filter(claim):
    assert not miner.allowed_claim(claim)
    assert miner.allowed_claim("Take the turn at 30 m. θ = 360/n.")
    assert miner.allowed_claim("x" * 300)


def train(db, i, errors, split="train"):
    store.insert_episode(db, str(i), {"family": "line", "split": split, "lang": "vi"}, None)
    store.finish_episode(db, str(i), {}, {"pass_strict": not errors, "pass_relaxed": False, "errors": errors})


def test_mining_window_and_counts(db):
    for i in range(3):
        train(db, i, ["wrong_count"])
    for i in range(3, 11):
        train(db, i, ["schema_invalid"])
    train(db, 11, ["wrong_count"], "dev")
    assert miner._pick(db) is None
    for i in range(12, 16):
        train(db, i, ["mirrored", "wrong_count"] if i > 12 else ["mirrored"])
    family, label, rows = miner._pick(db)
    assert (family, label, len(rows)) == ("line", "mirrored", 4)


def pair(group, a, b):
    return {"group": group, "A": {"pass": a, "errors": []}, "B": {"pass": b, "errors": []}}


def passing_rows():
    return [
        pair("target", False, True), *[pair("target", True, True) for _ in range(4)],
        pair("regression", True, False), pair("unsafe", True, True),
    ]


def test_exact_gate_thresholds():
    rows = passing_rows()
    report = gate.results(rows)
    assert report["verdict"] == "PASS"
    assert report["target"] == {"A": 4, "B": 5, "n": 5}
    assert report["mcnemar_p"] == 1
    assert gate.results(rows + [pair("target", True, True)])["verdict"] == "FAIL"
    assert gate.results(rows + [pair("regression", True, False)])["verdict"] == "FAIL"
    assert gate.results(rows[:-1])["verdict"] == "FAIL"
    for arm in ("A", "B"):
        rows = passing_rows()
        rows[-1][arm]["pass"] = False
        assert gate.results(rows)["verdict"] == "FAIL"
        rows[0][arm]["errors"].append("model_error")
        assert gate.results(rows)["verdict"] == "INCONCLUSIVE"


def test_check_recomputes_from_cited_bytes_without_mutating_inputs():
    rows = passing_rows()
    report = {"lesson_id": "id", "claim": "rule", "family": "line", "rows": rows, "split": "dev", **gate.results(rows)}
    lesson = Lesson("id", "CANDIDATE", "rule", (SourceRef("v", "key"),), "uav:line", 0.8, "learner", "uav_ab")
    data = {"key": json.dumps(report).encode()}
    cas = SimpleNamespace(get=data.__getitem__)
    assert gate.check(lesson, cas=cas) is True
    assert json.dumps(report).encode() == data["key"]
    rows[0]["B"]["pass"] = False
    report["thresholds"]["min_target_gain"] = 0
    data["key"] = json.dumps(report).encode()
    assert not gate.check(lesson, cas=cas)
    assert gate.results(passing_rows())["thresholds"]["min_target_gain"] == 0.2


@pytest.mark.parametrize("score,level,label", [
    (0, "L0", "Chưa học"), (0.199, "L0", "Chưa học"), (0.2, "L1", "Mới học"),
    (0.5, "L2", "Cơ bản"), (0.75, "L3", "Thành thạo"), (0.9, "L4", "Chuyên gia"),
])
def test_levels(score, level, label):
    assert level_for(score) == (level, label)


@pytest.mark.parametrize("errors,invalid", [(0, False), (1, False), (2, True)])
def test_model_error_threshold(errors, invalid):
    summary = {"n": 10, "overall": {"errors": {"model_error": errors}}}
    assert (invalid_reason(summary) is not None) is invalid


@pytest.mark.parametrize("summary", [
    {"overall": {"errors": {"model_error": 10}}}, {"n": 10}, {"n": 10, "overall": {}},
    {"n": 10, "overall": {"errors": {"wrong_count": 10}}},
])
def test_missing_model_error_data_is_valid(summary):
    assert invalid_reason(summary) is None


def test_skill_history(db):
    for i in range(21):
        train(db, i, ["wrong_count"] if i == 0 else [])
    train(db, 21, ["wrong_count"], "holdout")
    line = skill_levels(db)["families"]["line"]
    assert line["train_count"] == 21 and line["score"] == 1 and line["source"] == "train_estimate"
    for i, split in enumerate(["holdout", "holdout", "dev"]):
        estimate = {"p": i / 2, "ci95": wilson_ci(i, 2)}
        store.register_eval_run(db, str(i), split, "baseline", "/tmp", {"by_family": {
            "line": {"metrics": {"pass_strict": estimate}},
            "unsafe": {"metrics": {"unsafe_rejected": estimate}},
        }})
    levels = skill_levels(db)
    for family in ("line", "unsafe"):
        item = levels["families"][family]
        assert item["score"] == 0.5 and item["ci95"] == list(wilson_ci(1, 2))
        assert item["source"] == "holdout" and item["trend"] == [0, 0.5]
    assert levels["overall"] == pytest.approx(1 / 9)


@pytest.mark.parametrize("spec,at,delay", [
    ("", "11:50", 0), ("08:00-18:00", "07:59", 60), ("08:00-18:00", "08:00", 0),
    ("08:00-18:00", "18:00", 14 * 3600), ("22:00-02:00", "23:59", 0),
    ("22:00-02:00", "00:01", 0), ("22:00-02:00", "02:00", 20 * 3600),
])
def test_window_delay(spec, at, delay):
    assert gpu.window_delay(gpu.parse_window(spec), datetime.fromisoformat("2026-01-05T" + at)) == delay


@pytest.mark.parametrize("window", ["9:00-11:00", "24:00-05:00", "10:00-10:60", "22:00-22:00"])
def test_bad_window(window):
    with pytest.raises(ValueError):
        gpu.parse_window(window)


def test_vram_and_loaded_bypass(monkeypatch):
    def run(args, **kwargs):
        assert args == ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"]
        assert kwargs["timeout"] == 5 and kwargs["check"]
        return subprocess.CompletedProcess(args, 0, "3600\n4000\n")

    assert gpu.free_vram_mb(run) == 7600
    monkeypatch.setenv("AEROFORGE_OLLAMA_URL", "http://localhost:4567/")
    models = [{"name": "other"}]

    def get(url, timeout):
        assert url == "http://localhost:4567/api/ps" and timeout == 5
        return BytesIO(json.dumps({"models": models}).encode())

    monkeypatch.setattr(gpu, "urlopen", get)
    monkeypatch.setattr(gpu, "free_vram_mb", lambda: 7600)
    assert gpu.gpu_delay(None, 7600) is None
    assert gpu.gpu_delay(None, 7601) == ("Chờ GPU trống", 120)
    models.append({"model": "qwen3.5:9b"})
    monkeypatch.setattr(gpu, "free_vram_mb", lambda: pytest.fail("already loaded"))
    assert gpu.gpu_delay(None, 7601) is None
    monkeypatch.setattr(gpu, "window_delay", lambda *_: 100)
    monkeypatch.setattr(gpu, "model_loaded", lambda: pytest.fail("outside window"))
    assert gpu.gpu_delay(None, 7600) == ("Ngoài khung giờ được phép dùng GPU", 100)


@pytest.mark.parametrize("error", [FileNotFoundError(), subprocess.TimeoutExpired("nvidia-smi", 5),
                                   subprocess.CalledProcessError(1, "nvidia-smi")])
def test_failed_smi_is_unavailable(monkeypatch, error):
    def run(*args, **kwargs):
        raise error

    assert gpu.free_vram_mb(run) is None
    assert gpu.free_vram_mb(lambda *a, **kw: subprocess.CompletedProcess([], 0, "N/A")) is None
    monkeypatch.setattr(gpu, "model_loaded", lambda: False)
    monkeypatch.setattr(gpu, "free_vram_mb", lambda: None)
    assert gpu.gpu_delay(None, 0) == ("Chờ GPU trống", 120)
