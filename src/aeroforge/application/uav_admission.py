"""Admit a proposal against the checked-in experiment schema and operator policy."""

import hashlib
import json
import math
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, cast

from aeroforge.application.model_schema import SchemaViolation, load_schema, validate
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.domain.uav import ContentRef, ExperimentContract, MissionInputs, Simulator, Waypoint, valid_uav_id

_ROOT = Path(__file__).resolve().parents[3]
_SCHEMA = _ROOT / "contracts/uav"
_POLICY = _ROOT / "policies/uav.v1.json"
GEOFENCE_M = 250


class RejectionCode(StrEnum):
    RELEASE = "release"
    VEHICLE = "vehicle"
    WIND = "wind"
    DURATION = "duration"
    RESERVE = "reserve"
    VERIFIER = "verifier"
    GOAL = "goal_out_of_envelope"
    SCHEMA = "schema"
    RANGE = "range"
    PROFILE = "profile"
    GEOFENCE = "geofence"
    POLICY_HASH = "policy_hash"
    POLICY_ID = "policy_id"
    IMAGE_DIGEST = "image_digest"
    PX4_RELEASE = "px4_release"
    WORLD = "world"
    IDENTIFIER = "identifier"


class AdmissionRejected(ValueError):
    def __init__(self, code: RejectionCode, detail: str) -> None:
        self.code = code
        super().__init__(detail)


@dataclass(frozen=True)
class UavPolicy:
    id: str
    allowed_image_digest: str
    px4_release: str
    world: str
    world_sha256: str
    max_duration_s: int


@dataclass(frozen=True)
class AdmittedExperiment:
    contract: ExperimentContract
    policy: UavPolicy


def admit(
    proposal: object, *, policy_path: Path = _POLICY, schema_dir: Path = _SCHEMA, run_id: str | None = None,
) -> AdmittedExperiment:
    try:
        validate(proposal, load_schema(schema_dir, "experiment.v1"))
    except SchemaViolation as exc:
        code = RejectionCode.SCHEMA
        if exc.keyword == "range":
            code = RejectionCode.RANGE
        elif exc.keyword == "enum" and exc.path == "$.mission_profile":
            code = RejectionCode.PROFILE
        raise AdmissionRejected(code, str(exc)) from exc
    except InvalidStructuredOutput as exc:
        raise AdmissionRejected(RejectionCode.SCHEMA, str(exc)) from exc

    data = cast(dict[str, Any], proposal)
    if not valid_uav_id(data["experiment_id"]):
        raise AdmissionRejected(RejectionCode.IDENTIFIER, "Invalid experiment ID")
    if run_id is not None and not valid_uav_id(run_id, ascii_only=True):
        raise AdmissionRejected(RejectionCode.IDENTIFIER, "Invalid run ID")
    raw_policy = policy_path.read_bytes()
    policy_ref = ContentRef(**data["policy_ref"])
    if policy_ref.sha256 != hashlib.sha256(raw_policy).hexdigest():
        raise AdmissionRejected(RejectionCode.POLICY_HASH, "Policy SHA-256 differs from the pinned file")
    policy = UavPolicy(**json.loads(raw_policy))
    if policy_ref.id != policy.id:
        raise AdmissionRejected(RejectionCode.POLICY_ID, "Policy ID differs from the pinned file")

    simulator = Simulator(**data["simulator"])
    if simulator.image_digest != policy.allowed_image_digest:
        raise AdmissionRejected(RejectionCode.IMAGE_DIGEST, "Image digest is outside the pinned policy")
    if simulator.px4_release != policy.px4_release:
        raise AdmissionRejected(RejectionCode.PX4_RELEASE, "PX4 release is outside the pinned policy")
    if simulator.world_sha256 != policy.world_sha256:
        raise AdmissionRejected(RejectionCode.WORLD, "World SHA-256 is outside the pinned policy")

    inputs = data["inputs"]
    waypoints = tuple(Waypoint(**waypoint) for waypoint in inputs["waypoints"])
    for index, waypoint in enumerate(waypoints):
        if math.hypot(waypoint.north_m, waypoint.east_m) > GEOFENCE_M:
            raise AdmissionRejected(RejectionCode.GEOFENCE, f"Waypoint {index + 1} exceeds the 250 m geofence")

    return AdmittedExperiment(
        ExperimentContract(
            data["experiment_id"], simulator, data["mission_profile"],
            MissionInputs(
                inputs["takeoff_alt_m"], waypoints, inputs["cruise_speed_mps"], inputs["home_tolerance_m"],
            ),
            policy_ref, ContentRef(**data["verifier_ref"]),
        ),
        policy,
    )
