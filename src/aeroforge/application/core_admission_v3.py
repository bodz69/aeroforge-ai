"""MU7 admission. The inner mission retains every K4 constraint and pin."""

import json
from itertools import pairwise
from typing import cast

from aeroforge.application import core_admission as v2
from aeroforge.application.core_admission import Admitted, Row
from aeroforge.application.model_schema import SchemaViolation, load_schema, validate
from aeroforge.application.uav_admission import AdmissionRejected, RejectionCode as Code
from aeroforge.domain.core_release import POLICY as V2_POLICY, ROOT, digest
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.domain.uav import canonical_contract_json
from aeroforge.skills.geometry import closed_path, distance

POLICY = ROOT / "policies/uav.v3.json"
VERIFIER_POLICY = ROOT / "policies/uav_verifier.v3.json"
VERIFIER_ID = "uav.verifier.v3"


def verifier_sha256() -> str:
    paths = [
        POLICY,
        VERIFIER_POLICY,
        v2.SCHEMA / "experiment.v3.json",
        ROOT / "contracts/link/aerolink.v2.json",
        ROOT / "policies/failsafe_verifier.v1.json",
        ROOT / "src/aeroforge/application/core_admission_v3.py",
        ROOT / "src/aeroforge/verification/uav_verifier_v3.py",
        ROOT / "src/aeroforge/skills/geometry.py",
    ]
    hashes = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in paths}
    return digest(canonical_contract_json(dict(hashes, k4=v2.verifier_sha256())))


def proposal(
    run_id: str,
    inputs: object,
    vehicle: str = "quad_x_2kg",
    environment: Row | None = None,
    *,
    zones: list[Row] | None = None,
    start: float = 100,
    incident: Row | None = None,
) -> Row:
    return dict(
        v2.proposal(run_id, inputs, vehicle, environment),
        zones=[] if zones is None else zones,
        start=start,
        incident=incident,
        policy_ref=dict(id="uav.v3", sha256=digest(POLICY.read_bytes())),
        verifier_ref=dict(id=VERIFIER_ID, sha256=verifier_sha256()),
    )


def admit(value: object, *, run_id: str | None = None) -> Admitted:
    try:
        validate(value, load_schema(v2.SCHEMA, "experiment.v3"))
    except InvalidStructuredOutput as exc:
        code = (
            Code.RANGE
            if isinstance(exc, SchemaViolation) and exc.keyword == "range"
            else Code.SCHEMA
        )
        raise AdmissionRejected(code, str(exc)) from exc
    data = cast(Row, value)
    raw = POLICY.read_bytes()
    policy = json.loads(raw)
    if data["policy_ref"] != dict(id=policy["id"], sha256=digest(raw)):
        raise AdmissionRejected(Code.POLICY_HASH, "Unpinned admission policy")
    if data["verifier_ref"] != dict(id=VERIFIER_ID, sha256=verifier_sha256()):
        raise AdmissionRejected(Code.VERIFIER, "Unpinned verifier")
    if data["incident"] and type(data["incident"]["seed"]) is not int:
        raise AdmissionRejected(Code.SCHEMA, "Expected integer incident seed")
    sim = data["simulator"]
    if any(sim[k] != policy[k] for k in ("release_id", "release_sha256")):
        raise AdmissionRejected(Code.RELEASE, "Unpinned release")
    inner = {k: v for k, v in data.items() if k not in ("zones", "start", "incident")}
    inner.update(
        policy_ref=dict(id="uav.v2", sha256=digest(V2_POLICY.read_bytes())),
        verifier_ref=dict(id=v2.VERIFIER_ID, sha256=v2.verifier_sha256()),
    )
    base = v2.admit(inner, run_id=run_id)
    for a, b in pairwise(closed_path(data["inputs"])):
        if any(
            distance(a, b, z) < z["radius_m"] + policy["clearance_m"]
            for z in data["zones"]
        ):
            raise AdmissionRejected(Code.GEOFENCE, "Insufficient zone clearance")
    estimate = base.estimate
    if (
        estimate.wh
        > estimate.capacity_wh * (data["start"] - policy["min_reserve_pct"]) / 100
    ):
        raise AdmissionRejected(Code.RESERVE, "Insufficient starting charge")
    return Admitted(data, base.inputs, estimate, policy["max_duration_s"])


def runner_sha256() -> str:
    sources = sorted((ROOT / "src/aeroforge/core_runner_v3").glob("*.py"))
    sources.append(ROOT / "src/aeroforge/application/ground.py")
    return digest(
        canonical_contract_json({p.name: digest(p.read_bytes()) for p in sources})
    )
