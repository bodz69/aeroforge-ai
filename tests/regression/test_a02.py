"""A02: Frozen timestamps or large gaps let stale telemetry pass."""

import pytest

from aeroforge.verification.uav_verifier import verify


@pytest.mark.parametrize(("frozen", "check_name"), [(True, "telemetry_monotonic"), (False, "telemetry_gaps")])
def test_frozen_or_gapped_telemetry_fails(uav_evidence, frozen, check_name):
    rows = uav_evidence.rows("telemetry.jsonl")
    if frozen:
        rows[250]["t"] = rows[249]["t"]
        rows[250]["monotonic_s"] = rows[249]["monotonic_s"]
    else:
        del rows[350:375]
    uav_evidence.write_rows("telemetry.jsonl", rows)
    uav_evidence.refresh_integrity()

    result = verify(uav_evidence.directory, uav_evidence.contract_path)
    assert result.verdict == "FAIL"
    assert [check.name for check in result.checks if not check.ok] == [check_name]
