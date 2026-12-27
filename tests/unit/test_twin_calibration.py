import json
import math
from contextlib import closing
from itertools import pairwise

import pytest

from aeroforge.application.uav_admission import AdmissionRejected, GEOFENCE_M, admit
from aeroforge.application.legacy_contract import _contract
from aeroforge.domain.task import TaskState
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.skills.geometry import closed_path
from aeroforge.skills.telemetry import telemetry_csv
from aeroforge.twin import calibration as cal


def case():
    return {"case_id": "corner", "inputs": {
        "takeoff_alt_m": 6, "cruise_speed_mps": 4, "home_tolerance_m": 2,
        "waypoints": [{"north_m": 12, "east_m": 0}, {"north_m": 12, "east_m": 16}],
    }}


def synthetic():
    # Shift the launch position and include both preflight and postflight idle time.
    samples = [
        (0, 0, 0, 0, "LANDED"), (2, 0, 0, 0, "TAKEOFF"), (8, 0, 0, 6, "MISSION"),
        (10, 6, 3, 6, "MISSION"), (12, 11, 0, 6, "MISSION"),
        (14, 12, 8, 6, "MISSION"), (16, 12, 16, 6, "MISSION"),
        (17, 12, 16, 9, "RTL"), (24, 12, 16, 30, "RTL"),
        (26, 6, 8, 30, "RTL"), (28, 0, 0, 28, "LAND"),
        (58, 0, 0, 0, "LANDED"), (60, 0, 0, 0, "LANDED"),
    ]
    return telemetry_csv([{"t_s": t, "north_m": n + 10, "east_m": e - 2, "alt_m": h, "mode": mode}
                          for t, n, e, h, mode in samples])


def test_deterministic_admitted_cases():
    rows = cal.build_cases(78, 48)
    assert rows == cal.build_cases(78, 48) != cal.build_cases(79, 48)
    assert len({r["case_id"] for r in rows}) == 48
    assert {r["shape"] for r in rows[:4]} == {"straight", "L", "zigzag", "detour"}
    assert {len(r["inputs"]["waypoints"]) for r in rows} == {1, 2, 3, 4}
    for row in rows:
        assert row["wind"] == {"north_mps": 0, "east_mps": 0}
        inputs = admit(_contract("test", row["inputs"])).contract.inputs
        assert 1 <= inputs.cruise_speed_mps <= 10
        path = closed_path(row["inputs"])
        assert all(a != b and math.hypot(*b) <= GEOFENCE_M for a, b in pairwise(path))
        pred = cal.twin_prediction(row)
        assert len(pred["waypoint_arrivals_s"]) == len(inputs.waypoints)
        assert all(0 < b["t_s"] - a["t_s"] <= .500001 for a, b in pairwise(pred["track"]))
    with pytest.raises(ValueError):
        cal.build_cases(1, 0)


def test_exact_twin_path_and_vertical_phases():
    pred = cal.twin_prediction(case())
    assert pred["waypoint_arrivals_s"] == [9, 13]
    assert pred["rtl_start_s"] == 21
    assert pred["home_arrival_s"] == 25
    assert pred["total_s"] == 55
    at = {p["t_s"]: (p["north_m"], p["east_m"], p["alt_m"], p["mode"]) for p in pred["track"]}
    assert at[0] == (0, 0, 0, "TAKEOFF")
    assert at[6] == (0, 0, 6, "CRUISE")
    assert at[9] == (12, 0, 6, "CRUISE")
    assert at[13] == (12, 16, 6, "RTL_CLIMB")
    assert at[21] == (12, 16, 30, "RTL")
    assert at[23] == (6, 8, 30, "RTL")
    assert at[25] == (0, 0, 30, "LAND")
    assert at[55] == (0, 0, 0, "LANDED")


def test_downsampling_a_perfect_turn_does_not_create_cross_track_error():
    # A nearest sample can be past the waypoint on the outgoing segment.
    for row in cal.build_cases(73, 24):
        prediction = cal.twin_prediction(row)
        samples = []
        for t in range(math.ceil(prediction["total_s"]) + 1):
            p = min(prediction["track"], key=lambda point: abs(point["t_s"] - t))
            mode = {"CRUISE": "MISSION", "RTL_CLIMB": "RTL"}.get(p["mode"], p["mode"])
            samples.append({**p, "t_s": t, "mode": mode})
        result = cal.compare(row, telemetry_csv(samples))
        assert result["cross_track_max_m"] < 1e-9
        assert abs(result["total"]["error_s"]) <= 1


def test_hand_computed_timing_reach_and_finite_segment_errors():
    result = cal.compare(case(), synthetic())
    first, second, rtl = result["legs"]
    assert first["error_s"] == -1 and first["error_pct"] == -25
    assert first["px4_arrival_s"] == 10
    assert second["error_s"] == rtl["error_s"] == 0
    assert rtl["target"] == "RTL" and rtl["px4_s"] == 4
    assert result["waypoint_reach_error_m"] == [1, 0]
    assert result["total"]["px4_s"] == 56 and result["total"]["error_s"] == -1
    assert result["cross_track_max_m"] == 3
    assert result["cross_track_rms_m"] == pytest.approx(math.sqrt(9 / 8))
    # Overshooting along the extension of the first segment still counts as error.
    overshoot = synthetic().replace("12,21,-2", "12,23,-2")
    assert cal.compare(case(), overshoot)["cross_track_rms_m"] == pytest.approx(math.sqrt(10 / 8))


@pytest.mark.parametrize("change", [
    lambda s: "", lambda s: s.replace("12,21", "10,21"),
    lambda s: s.replace("12,21", "12,nan"), lambda s: s.replace("RTL", "MISSION"),
    lambda s: s.replace("LANDED", "LAND"), lambda s: s.replace("12,21", "12,15"),
])
def test_rejects_invalid_or_incomplete_logs(change):
    with pytest.raises(ValueError):
        cal.compare(case(), change(synthetic()))


def test_case_bootstrap_and_no_holdout_fit():
    rows = []
    for i in range(8):
        row = cal.compare(case(), synthetic())
        row["case_id"] = str(i)
        for leg in row["legs"][:-1]:
            leg.update(error_s=-2, error_pct=-50, px4_s=4, twin_s=2)
        rows.append(row)
    study = cal.report(rows)
    assert study == cal.report(rows)
    assert not study["battery_calibrated"]
    agg = study["aggregates"]
    assert agg["leg_time_error_pct"]["mean"]["value"] == pytest.approx(-100 / 3)
    assert agg["leg_time_absolute_error_pct"]["p95"] == {"value": 50, "ci95": [50, 50]}
    assert agg["cross_track_rms_m"]["median"]["ci95"] == pytest.approx([math.sqrt(9 / 8)] * 2)
    correction = study["correction"]
    assert correction["add_seconds_per_outbound_leg"] == 2
    assert correction["evaluation_baseline"]["mape_pct"] == 50
    assert correction["evaluation_corrected"]["mae_s"] == 0
    assert len(correction["train_ids"]) == len(correction["evaluation_ids"]) == 4
    assert set(correction["train_ids"]).isdisjoint(correction["evaluation_ids"])
    for row in rows:
        if row["case_id"] in correction["evaluation_ids"]:
            for leg in row["legs"][:-1]:
                leg.update(error_s=-7, px4_s=9, error_pct=-700 / 9)
    changed = cal.report(rows)["correction"]
    assert changed["add_seconds_per_outbound_leg"] == 2
    assert changed["evaluation_corrected"]["mae_s"] == 5


def test_csv_cli_and_manifest_checks(tmp_path):
    cases, flights, out = (tmp_path / f for f in ("cases.jsonl", "flights.jsonl", "report.json"))
    cal.main(["plan", "--seed", "1", "--n", "4", "--out", str(cases)])
    assert [json.loads(line) for line in cases.read_text().splitlines()] == cal.build_cases(1, 4)
    cases.write_text(json.dumps(case()))
    (tmp_path / "track.csv").write_text(synthetic())
    mapping = json.dumps({"case_id": "corner", "telemetry_csv": "track.csv"}) + "\n"
    flights.write_text(mapping)
    args = ["compare", "--cases", str(cases), "--flights", str(flights), "--out", str(out)]
    cal.main(args)
    study = json.loads(out.read_text())
    assert study["cases"][0]["total"]["error_s"] == -1
    assert study["correction"] is None
    for invalid in (mapping * 2, mapping.replace("corner", "other"), mapping.replace("telemetry_csv", "flight_task_id")):
        flights.write_text(invalid)
        with pytest.raises(SystemExit):
            cal.main(args)


def test_control_plane_submission_and_recorded_cas_replay(tmp_path, uav_evidence):
    # Only local SQLite and recorded artifacts. No worker, provider, SSH or SITL.
    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db)
    contract = uav_evidence.read("contract.json")
    rows = [{"case_id": "smoke", "inputs": contract["inputs"]}, case()]
    cases, flights, out = (tmp_path / f for f in ("cases.jsonl", "flights.jsonl", "report.json"))
    cases.write_text("".join(json.dumps(r) + "\n" for r in rows))
    common = ["--data-dir", str(tmp_path), "--cases", str(cases)]
    submit = ["submit", *common, "--out", str(flights)]
    cal.main(submit)
    with pytest.raises(SystemExit):
        cal.main(submit)
    tasks = [json.loads(line)["flight_task_id"] for line in flights.read_text().splitlines()]
    compare = ["compare", *common, "--flights", str(flights), "--out", str(out)]
    with pytest.raises(SystemExit):
        cal.main(compare)
    with cal._control(tmp_path) as control:
        bad = case()
        bad["inputs"]["cruise_speed_mps"] = 11
        with pytest.raises(AdmissionRejected):
            cal.submit(control, bad)
        assert len(control.experiments()) == 2
        repo = SqliteArtifactRepository(control.db)
        for task_id, row in zip(tasks, rows, strict=True):
            task, goal, profile = control.experiment_input(task_id)
            assert task.kind == "uav_experiment" and profile == "coder_primary"
            assert json.dumps(row["inputs"], sort_keys=True) in goal
            assert control.task(task_id)["state"] == "READY"
            for state in (TaskState.LEASED, TaskState.RUNNING, TaskState.VERIFYING, TaskState.COMPLETED):
                control.tasks.change_state(task_id, state, "fixture")
            for name, source in [
                ("contract.json", uav_evidence.contract_path),
                ("evidence/telemetry.jsonl", uav_evidence.directory / "telemetry.jsonl"),
                ("verification.json", b'{"verdict":"PASS"}'),
            ]:
                digest = control.cas.put(source).name
                with repo.transaction():
                    artifact = repo.create("uav", f"{task_id}/{name}", digest, "fixture", "{}")
                    repo.mark_finalized(artifact.artifact_id, artifact.revision)
    cal.main(compare)
    study = json.loads(out.read_text())
    assert study["excluded"][0]["case_id"] == "corner"
    result, = study["cases"]
    assert result["case_id"] == "smoke"
    assert 29 < result["px4_rtl_peak_m"] < 31
    assert max(result["waypoint_reach_error_m"]) < 2
    assert 65 < result["total"]["px4_s"] < 75
