"""A03: Evidence originating from another run or contract can be spliced into a run."""

import pytest

from aeroforge.verification.uav_verifier import verify


@pytest.mark.parametrize(("artifact", "field", "value", "check_name"), [
    ("telemetry.jsonl", "run_id", "another-run", "run_binding"),
    ("events.jsonl", "experiment_contract_sha256", "a" * 64, "artifact_contract_binding"),
    ("ground_truth.json", "run_id", "another-run", "run_binding"),
])
def test_splice_fails_even_with_updated_artifact_hash(uav_evidence, artifact, field, value, check_name):
    if artifact.endswith(".jsonl"):
        rows = uav_evidence.rows(artifact)
        rows[-1][field] = value
        uav_evidence.write_rows(artifact, rows)
    else:
        ground = uav_evidence.read(artifact)
        ground[field] = value
        uav_evidence.write_json(artifact, ground)
    uav_evidence.refresh_integrity()

    result = verify(uav_evidence.directory, uav_evidence.contract_path)
    assert result.verdict == "FAIL"
    assert [check.name for check in result.checks if not check.ok] == [check_name]
