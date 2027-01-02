"""Synthetic reducer tables only. No RflyMAD files, registry changes or provider calls."""

import gzip
import json
from types import SimpleNamespace

import pytest

from aeroforge.application.model_schema import validate
from aeroforge.domain.model import ModelTimeout
from scripts import real_log_review as skill, real_logs as pilot


def table(length=8, **changes):
    base = dict(landed=0, inn_gps_n=0, inn_gps_e=0, inn_baro=0, mag_norm_sd=0.01,
                inn_gps_vd=0, inn_gps_vn=0, inn_gps_ve=0, volt=24, acc_z=-9.81,
                vx=0, vy=0, motor_0=1300, motor_1=1300, motor_2=1300, motor_3=1300)
    return [dict(base, t_s=t) | (changes if t >= 16 else {}) for t in range(12, 12 + length)]


def task(label, **changes):
    return dict(split="train", goal="Review", input=skill.view(table(**changes)),
                reference=dict(label=label, time_s=None if label == "NO_FAULT" else 16))


CASES = {
    "GPS": dict(inn_gps_n=-6),
    "BAROMETER": dict(inn_baro=-11),
    "MAGNETOMETER": dict(inn_mag_z=-0.061),
    "ACCELEROMETER": dict(inn_gps_vd=-0.61),
    "GYROSCOPE": dict(inn_gps_vn=-0.2, inn_gps_ve=0.2),
    "MOTOR": dict(motor_2=1411),
    "NO_FAULT": dict(inn_gps_e=5, inn_baro=10, mag_norm_sd=0.06, inn_gps_vd=0.6,
                     inn_gps_ve=0.22, motor_1=1445, volt=23, vx=5),
}


@pytest.mark.parametrize("label", CASES)
def test_signal_sheet_and_limits(label):
    row = task(label, **CASES[label])
    answer = skill.solve(row["input"])
    validate(answer, pilot.SCHEMA)
    assert skill.grade(row, answer)["pass_strict"]
    lines = answer["sheet"]["windows"]
    assert len(lines) == 2 and lines[0].endswith("ok")
    assert lines[1].endswith("ok" if label == "NO_FAULT" else "BROKEN " + label)
    assert len(answer["sheet"]["broken"]) == int(label != "NO_FAULT")
    if label == "MOTOR":
        assert "1410-1411=-1" in lines[1]


def test_order_gaps_startup_and_tail():
    source = table(10, inn_baro=23, inn_gps_e=12)
    source[3]["inn_gps_vd"] = source[4]["inn_gps_vd"] = 1
    source[0].update(landed=1, inn_gps_e=100)
    windows = skill.view([dict(t_s=11, landed=0, inn_gps_e=100), *source])
    assert windows[0][2] == 0 and windows[-1][:2] == [20, 21]
    assert skill.solve(windows)["label"] == "ACCELEROMETER"  # Pair crosses a window.
    del source[4]
    answer = skill.solve(skill.view(source))
    assert answer["label"] == "GPS" and answer["time_s"] == 17
    assert [s.split()[0] for s in answer["sheet"]["broken"]] == ["GPS", "BAROMETER"]
    sparse = skill.view([dict(t_s=12, landed=0, mag_norm_sd=0.12)])
    assert sparse == [[12, 12, None, None, 120, None, None, None]]
    assert skill.solve(sparse)["label"] == "MAGNETOMETER"
    long = skill.view([dict(t_s=t, landed=0, inn_baro=20 if t == 500 else 0) for t in range(12, 501)])
    assert len(long) <= 90 and long[-1][1] == 500 and long[-1][3] == 20


def test_grader_keeps_exact_start_and_null():
    row = task("GPS")
    row["reference"]["time_s"] = 16.01
    for t in (13, 20, None, True, "16"):
        result = skill.grade(row, dict(label="GPS", time_s=t))
        assert result["pass_relaxed"] and not result["pass_strict"]
    assert skill.grade(row, dict(label="GPS", time_s=19.01))["pass_strict"]
    assert not skill.grade(row, dict(label="MOTOR", time_s=16))["pass_relaxed"]
    for bad in (dict(label="NO_FAULT", time_s=0), dict(label="NO_FAULT")):
        assert not skill.grade(task("NO_FAULT"), bad)["pass_strict"]
    assert not skill.grade(row, None, "model_error")["pass_relaxed"]


def test_private_role_and_request():
    rows = [task(label, **values) for label, values in CASES.items()]
    role = skill.examples(rows, pilot.SCHEMA)
    assert role.count("\nExample ") == 7
    assert list(pilot.SCHEMA["properties"])[0] == "sheet"
    assert pilot.SCHEMA["properties"]["label"]["enum"] == skill.LABELS
    row = dict(rows[0], task_id="abc", case="secret", status="secret", control_last=["secret"])
    before = pilot.request(row, role).messages
    assert before == pilot.request(dict(row, reference={}, subset=True, split="dev"), role).messages
    assert not any(s in before[1]["content"] for s in ("secret", "GPS", "fault", "BROKEN", "label"))
    with pytest.raises(ValueError):
        skill.examples([dict(row, split="dev")], pilot.SCHEMA)


def test_load_resume_and_score(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "dev"
    folder.mkdir()
    for i in range(2):
        with gzip.open(folder / f"case{i}.json.gz", "wt") as f:
            json.dump(dict(part="dev", label="MOTOR", fault_start_s=16, fault_full_s=16,
                           control_last=["id", "1", "0.8", "1", "1", "1"], table=table(motor_0=1500)), f)
    rows = pilot.build(folder)
    assert len(rows) == 2 and all(r["subset"] for r in rows)
    assert all(skill.grade(r, output)["pass_strict"] for r, output, _ in pilot.detect(rows))
    calls = []
    answer = skill.solve(rows[0]["input"])

    def fake(self, request, *, repair_invalid):
        calls.append(request.trace.task_id)
        if len(calls) == 2:
            raise ModelTimeout()
        return SimpleNamespace(parsed=answer)

    monkeypatch.setattr(pilot.Gateway, "call", fake)
    monkeypatch.setattr(skill, "solve", lambda _: pytest.fail("solver during pilot"))
    out = tmp_path / "out"
    first = next(pilot.pilot(rows, "role", out, run=True))
    with pytest.raises(ValueError, match="Incomplete"):
        list(pilot.pilot(rows, "role", out))
    resumed = list(pilot.pilot(rows, "role", out, run=True))
    assert resumed[0] == first and len(set(calls)) == len(calls) == 2
    pilot.report(pilot.pilot(rows, "role", out))
    printed = capsys.readouterr().out
    assert printed.count("ERROR ") == 1 and "ModelTimeout" in printed and "ALL 2 1 1" in printed
    with pytest.raises(ValueError, match="changed"):
        list(pilot.pilot(rows, "changed", out, run=True))
