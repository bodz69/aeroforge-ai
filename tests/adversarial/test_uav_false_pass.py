"""Challenge the verifier with mutations of a captured PX4 SITL flight."""

import json
import subprocess
import sys
import unittest

import pytest
from conftest import GOLDEN

from aeroforge.verification.uav_verifier import DEFAULT_POLICY, verifier_sha256, verify


def _assert_failure(result, check_name, verdict="FAIL"):
    assert result.verdict == verdict
    assert any(check.name == check_name and not check.ok for check in result.checks), result.checks


@unittest.skipUnless(GOLDEN.exists(), "awaiting re-flown golden smoke-002")
def test_golden_flight_passes(uav_evidence):
    before = {file.name: file.read_bytes() for file in uav_evidence.directory.iterdir()}
    result = verify(uav_evidence.directory, uav_evidence.contract_path, DEFAULT_POLICY)
    assert result.verdict == "PASS"
    assert result.verifier_sha256 == verifier_sha256()
    assert result.contract_sha256 == uav_evidence.read("manifest.json")["experiment_contract_sha256"]
    assert all(check.ok for check in result.checks)
    report = json.loads((uav_evidence.directory.parent / "verification.json").read_bytes())
    assert report["verdict"] == "PASS"
    assert report["effective_thresholds"]["home_tolerance_m"] == 1.5
    assert {file.name: file.read_bytes() for file in uav_evidence.directory.iterdir()} == before


@unittest.skipUnless(GOLDEN.exists(), "awaiting re-flown golden smoke-002")
def test_golden_flight_passes_cli_replay(uav_evidence):
    replay = subprocess.run(
        [
            sys.executable, "-m", "aeroforge.verification", "replay", uav_evidence.directory,
            "--contract", uav_evidence.contract_path,
        ],
        capture_output=True, text=True, check=False,
    )
    assert replay.returncode == 0, replay.stdout + replay.stderr
    assert json.loads(replay.stdout)["verdict"] == "PASS"


def test_smoke_001_fails_current_admission_policy(smoke_001):
    result = verify(smoke_001.directory, smoke_001.contract_path)
    _assert_failure(result, "contract_policy")
    assert any(
        check.name == "contract_policy" and check.detail.startswith("policy_hash:")
        for check in result.checks
    )


def test_cli_sha_prints_default_verifier_hash():
    result = subprocess.run(
        [sys.executable, "-m", "aeroforge.verification", "sha"],
        capture_output=True, text=True, check=True,
    )
    assert result.stdout == verifier_sha256() + "\n"


@pytest.mark.parametrize(("field", "value", "failed_check"), [
    ("experiment_contract_sha256", "1" * 64, "contract_binding"),
    ("policy_sha256", "2" * 64, "policy_binding"),
    ("verifier_sha256", "3" * 64, "verifier_binding"),
    ("runner_sha256", "not-a-hash", "runner_reference"),
    ("simulator_image_digest", "sha256:" + "4" * 64, "simulator_image"),
    ("run_id", "different-run", "run_binding"),
    ("finalized_wall_time", 1, "freshness"),
])
def test_manifest_field_tampering(uav_evidence, field, value, failed_check):
    manifest = uav_evidence.read("manifest.json")
    manifest[field] = value
    uav_evidence.write_json("manifest.json", manifest)
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), failed_check)


@pytest.mark.parametrize("lifecycle", ["INTERRUPTED", "CANCELLED", "RECOVERY_FAILED"])
def test_incomplete_lifecycle_never_passes(uav_evidence, lifecycle):
    manifest = uav_evidence.read("manifest.json")
    manifest["lifecycle"] = lifecycle
    uav_evidence.write_json("manifest.json", manifest)
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "lifecycle", "NOT_VERIFIED")


@pytest.mark.parametrize("change", ["digest", "size", "duplicate", "unsafe_name"])
def test_artifact_inventory_and_hashes(uav_evidence, change):
    manifest = uav_evidence.read("manifest.json")
    first = manifest["artifacts"][0]
    if change == "digest":
        first["sha256"] = "1" * 64
    elif change == "size":
        first["bytes"] += 1
    elif change == "duplicate":
        manifest["artifacts"][1] = first
    else:
        first["name"] = "../telemetry.jsonl"
    uav_evidence.write_json("manifest.json", manifest)
    check = "integrity:telemetry.jsonl" if change in ("digest", "size") else "artifact_inventory"
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), check)


@pytest.mark.parametrize("artifact", ["manifest.json", "telemetry.jsonl", "events.jsonl", "ground_truth.json"])
def test_missing_evidence_never_passes(uav_evidence, artifact):
    (uav_evidence.directory / artifact).unlink()
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "evidence_readable", "NOT_VERIFIED")


def test_unreadable_evidence_never_passes(uav_evidence):
    (uav_evidence.directory / "telemetry.jsonl").write_bytes(b"\xff\n")
    uav_evidence.refresh_integrity()
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "evidence_readable", "NOT_VERIFIED")


@pytest.mark.parametrize(("row", "field", "value", "failed_check"), [
    (120, "north", 260, "geofence"),
    (120, "rel_alt", 41, "max_altitude"),
    (120, "north", None, "position_coverage"),
    (-1, "armed", True, "landed_and_disarmed"),
    (-1, "in_air", True, "landed_and_disarmed"),
    (-1, "landed_state", "LANDING", "landed_and_disarmed"),
])
def test_rehashed_telemetry_point_mutations(uav_evidence, row, field, value, failed_check):
    telemetry = uav_evidence.rows("telemetry.jsonl")
    telemetry[row][field] = value
    uav_evidence.write_rows("telemetry.jsonl", telemetry)
    uav_evidence.refresh_integrity()
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), failed_check)


def test_rehashed_telemetry_drops_rows(uav_evidence):
    telemetry = uav_evidence.rows("telemetry.jsonl")
    uav_evidence.write_rows("telemetry.jsonl", telemetry[::3] + telemetry[-1:])
    uav_evidence.refresh_integrity()
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "telemetry_rate")


def test_rehashed_telemetry_removes_rtl_mode(uav_evidence):
    telemetry = uav_evidence.rows("telemetry.jsonl")
    for row in telemetry:
        if row["flight_mode"] == "RETURN_TO_LAUNCH":
            row["flight_mode"] = "HOLD"
    uav_evidence.write_rows("telemetry.jsonl", telemetry)
    uav_evidence.refresh_integrity()
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "return_to_launch")


def test_rehashed_ground_truth_cannot_hide_failed_return(uav_evidence):
    telemetry = uav_evidence.rows("telemetry.jsonl")
    telemetry[-1]["lat"] += 0.0001
    uav_evidence.write_rows("telemetry.jsonl", telemetry)
    ground = uav_evidence.read("ground_truth.json")
    ground.update(final_position=ground["home_position"], distance_to_home_m=0, home_tolerance_m=100)
    uav_evidence.write_json("ground_truth.json", ground)
    uav_evidence.refresh_integrity()
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "return_home")


@pytest.mark.parametrize("change", ["shift", "reverse"])
def test_waypoint_contract_mismatch_with_rebound_artifacts(uav_evidence, change):
    contract = uav_evidence.read("contract.json")
    if change == "shift":
        contract["inputs"]["waypoints"][0]["north_m"] += 20
    else:
        contract["inputs"]["waypoints"].reverse()
    uav_evidence.bind_contract(contract)
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "waypoint_1")


def test_rehashed_events_swap_waypoint_order(uav_evidence):
    events = uav_evidence.rows("events.jsonl")
    for row in events:
        swapped = {"waypoint_1": "waypoint_2", "waypoint_2": "waypoint_1"}
        row["step"] = swapped.get(row["step"], row["step"])
    uav_evidence.write_rows("events.jsonl", events)
    uav_evidence.refresh_integrity()
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "event_sequence")


def test_large_contract_tolerance_cannot_pass(uav_evidence):
    contract = uav_evidence.read("contract.json")
    contract["inputs"]["home_tolerance_m"] = 100
    uav_evidence.bind_contract(contract)
    result = verify(uav_evidence.directory, uav_evidence.contract_path)
    _assert_failure(result, "contract_policy")
    assert result.effective_thresholds["home_tolerance_m"] == 2.0


def test_finalization_after_freshness_window_fails(uav_evidence):
    manifest = uav_evidence.read("manifest.json")
    manifest["finalized_wall_time"] += 3601
    uav_evidence.write_json("manifest.json", manifest)
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path), "freshness")


def test_changed_verifier_policy_bytes_break_binding(uav_evidence, tmp_path):
    policy = tmp_path / "changed-policy.json"
    policy.write_bytes(DEFAULT_POLICY.read_bytes() + b"\n")
    _assert_failure(verify(uav_evidence.directory, uav_evidence.contract_path, policy), "verifier_binding")
