"""A14: A single telemetry row or a motionless flight that never becomes airborne can pass."""

import pytest

from aeroforge.verification.uav_verifier import verify


@pytest.mark.parametrize(("single_row", "check_name"), [(True, "min_samples"), (False, "takeoff")])
def test_minimal_or_motionless_telemetry_fails(uav_evidence, single_row, check_name):
    rows = uav_evidence.rows("telemetry.jsonl")
    if single_row:
        rows = rows[-1:]
    else:
        parked = {key: value for key, value in rows[-1].items() if key not in {"t", "monotonic_s"}}
        rows = [dict(row, **parked) for row in rows]
    uav_evidence.write_rows("telemetry.jsonl", rows)
    uav_evidence.refresh_integrity()

    result = verify(uav_evidence.directory, uav_evidence.contract_path)
    assert result.verdict == "FAIL"
    assert any(check.name == check_name and not check.ok for check in result.checks)
