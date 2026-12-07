"""B02: A run or experiment identifier containing a path can escape the evidence directory."""

import asyncio
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from aeroforge.application.uav_admission import AdmissionRejected, RejectionCode, admit
from aeroforge.uav_runner.runner import run_experiment

POLICY_PATH = Path(__file__).resolve().parents[2] / "policies/uav.v1.json"


@pytest.mark.parametrize("identifier", ["../escape", "nested/escape"])
@pytest.mark.parametrize("field", ["run_id", "experiment_id"])
def test_admission_and_runner_reject_path_identifiers(smoke_001, tmp_path, identifier, field):
    proposal = smoke_001.read("contract.json")
    proposal["policy_ref"]["sha256"] = hashlib.sha256(POLICY_PATH.read_bytes()).hexdigest()
    admitted = admit(proposal)
    run_id = "safe-run"
    if field == "experiment_id":
        proposal["experiment_id"] = identifier
        admitted = replace(admitted, contract=replace(admitted.contract, experiment_id=identifier))
    else:
        run_id = identifier
    with pytest.raises(AdmissionRejected) as exc:
        admit(proposal, run_id=run_id)
    assert exc.value.code is RejectionCode.IDENTIFIER

    def unexpected_docker_call(*args):
        pytest.fail("Unadmitted identifiers must be rejected before starting Docker")

    out = tmp_path / "runs" / "safe-output"
    before = set(tmp_path.rglob("*"))
    with pytest.raises(ValueError, match="(Run|experiment) ID"):
        asyncio.run(run_experiment(
            admitted, out, run_id, 1, docker=unexpected_docker_call, lock_path=tmp_path / "host.lock",
        ))
    assert set(tmp_path.rglob("*")) == before
