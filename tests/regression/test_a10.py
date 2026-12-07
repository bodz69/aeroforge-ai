"""A10: Events with no takeoff, including a log with only land, can pass."""

import pytest

from aeroforge.verification.uav_verifier import verify


@pytest.mark.parametrize("only_land", [False, True])
def test_event_log_requires_the_takeoff_and_mission_sequence(uav_evidence, only_land):
    rows = uav_evidence.rows("events.jsonl")
    if only_land:
        rows = [dict(rows[-1], step="land")]
    else:
        rows = [row for row in rows if row["step"] != "takeoff"]
    uav_evidence.write_rows("events.jsonl", rows)
    uav_evidence.refresh_integrity()

    result = verify(uav_evidence.directory, uav_evidence.contract_path)
    assert result.verdict == "FAIL"
    assert any(check.name == "event_sequence" and not check.ok for check in result.checks)
