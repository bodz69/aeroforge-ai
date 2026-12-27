"""V1 experiment factory retained for frozen research and calibration."""

import hashlib
import json
from pathlib import Path

from aeroforge.application import uav_admission
from aeroforge.verification import uav_verifier

_ROOT = Path(__file__).resolve().parents[3]
_POLICY = _ROOT / "policies/uav.v1.json"
_CONTRACT_SCHEMA = _ROOT / "contracts/uav/experiment.v1.json"


def _contract(experiment_id: str, inputs: object) -> dict[str, object]:
    raw_policy = _POLICY.read_bytes()
    policy = uav_admission.UavPolicy(**json.loads(raw_policy))
    mission_profile, = json.loads(_CONTRACT_SCHEMA.read_bytes())["properties"]["mission_profile"]["enum"]
    return {
        "experiment_id": experiment_id,
        "simulator": {
            "px4_release": policy.px4_release,
            "image_digest": policy.allowed_image_digest,
            "world_sha256": policy.world_sha256,
        },
        "mission_profile": mission_profile,
        "inputs": inputs,
        "policy_ref": {"id": policy.id, "sha256": hashlib.sha256(raw_policy).hexdigest()},
        "verifier_ref": {"id": uav_verifier.VERIFIER_ID, "sha256": uav_verifier.verifier_sha256()},
    }


def admit_v1(run_id: str, inputs: object) -> tuple[bytes, int]:
    admitted = uav_admission.admit(_contract(run_id, inputs), run_id=run_id)
    return admitted.contract.canonical_json(), admitted.policy.max_duration_s
