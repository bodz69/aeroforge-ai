"""M1: A contract or runner can loosen a home tolerance until a failed return passes."""

import pytest

from aeroforge.verification.uav_verifier import verify


@pytest.mark.parametrize("tolerance_source", ["contract", "ground_truth"])
def test_home_tolerance_is_capped_by_policy(uav_evidence, tolerance_source):
    contract = uav_evidence.read("contract.json")
    if tolerance_source == "contract":
        contract["inputs"]["home_tolerance_m"] = 5
        uav_evidence.bind_contract(contract)

    telemetry = uav_evidence.rows("telemetry.jsonl")
    telemetry[-1]["north"] += 3.0
    uav_evidence.write_rows("telemetry.jsonl", telemetry)
    ground = uav_evidence.read("ground_truth.json")
    ground.update(distance_to_home_m=0, home_tolerance_m=100)
    uav_evidence.write_json("ground_truth.json", ground)
    uav_evidence.refresh_integrity()

    result = verify(uav_evidence.directory, uav_evidence.contract_path)
    assert result.verdict == "FAIL"
    assert result.effective_thresholds["home_tolerance_m"] == (2.0 if tolerance_source == "contract" else 1.5)
    assert [check.name for check in result.checks if not check.ok] == ["return_home"]
