"""Offline v2 contract creation and deterministic preflight budget."""

import json
import math
from dataclasses import dataclass
from typing import Any, cast

from aeroforge.application.model_schema import SchemaViolation, load_schema, validate
from aeroforge.application.uav_admission import AdmissionRejected, RejectionCode as Code
from aeroforge.domain.core_release import POLICY, RELEASE, ROOT, digest
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.domain.uav import MissionInputs, Waypoint, canonical_contract_json, valid_uav_id

type Row = dict[str, Any]
VERIFIER_ID = "uav.verifier.v2"
VERIFIER_POLICY = ROOT / "policies/uav_verifier.v2.json"
SCHEMA = ROOT / "contracts/uav"
VEHICLES = ROOT / "contracts/core/vehicles"


def verifier_sha256() -> str:
    sources = [
        "__init__.py",
        "application/__init__.py",
        "domain/__init__.py",
        "verification/__init__.py",
        "verification/uav_verifier_v2.py",
        "verification/uav_verifier.py",
        "application/core_admission.py",
        "application/uav_admission.py",
        "application/model_schema.py",
        "domain/core_release.py",
        "domain/uav.py",
        "domain/model.py",
    ]
    paths = [ROOT / "src/aeroforge" / name for name in sources]
    paths += [SCHEMA / "experiment.v2.json", VERIFIER_POLICY, POLICY, ROOT / "contracts/link/aerolink.v1.json"]
    return digest(canonical_contract_json({str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in paths}))


def proposal(run_id: str, inputs: object, vehicle: str = "quad_x_2kg", environment: Row | None = None) -> Row:
    raw = POLICY.read_bytes()
    policy = json.loads(raw)
    if vehicle not in policy["vehicles"]:
        raise AdmissionRejected(Code.VEHICLE, "Unknown vehicle")
    return dict(
        experiment_id=run_id,
        mission_profile="takeoff_navigate_rth_land.v1",
        inputs=inputs,
        simulator=dict(
            engine="aeroforge.sim6",
            release_id=policy["release_id"],
            release_sha256=policy["release_sha256"],
            vehicle_id=vehicle,
            vehicle_sha256=digest((VEHICLES / f"{vehicle}.json").read_bytes()),
        ),
        environment=environment
        if environment is not None
        else dict(north_mps=0, east_mps=0, gust_sigma_mps=0.35, gust_tau_s=2, seed=0),
        policy_ref=dict(id=policy["id"], sha256=digest(raw)),
        verifier_ref=dict(id=VERIFIER_ID, sha256=verifier_sha256()),
    )


@dataclass(frozen=True)
class Estimate:
    seconds: float
    wh: float
    capacity_wh: float


def estimate(mission: MissionInputs, spec: Row) -> Estimate:
    points = [(0.0, 0.0), *((p.north_m, p.east_m) for p in mission.waypoints), (0.0, 0.0)]
    distance = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    seconds = 1.1 * (
        distance / mission.cruise_speed_mps + mission.takeoff_alt_m * (1 + 1 / 1.5) + 3 * (len(points) - 1) + 6
    )
    rotors = {"quad_x": 4, "hexa_x": 6}[spec["frame"]]
    omega = math.sqrt(9.80665 * spec["mass_kg"] / (rotors * spec["prop"]["k_thrust"]))
    hover_w = rotors * spec["prop"]["k_torque"] * omega**3 / spec["motor"]["efficiency"]
    pack = spec["battery"]
    return Estimate(seconds, seconds * 1.25 * hover_w / 3600, 3.7 * pack["cells"] * pack["capacity_mah"] / 1000)


@dataclass(frozen=True)
class Admitted:
    data: Row
    inputs: MissionInputs
    estimate: Estimate
    max_duration_s: int

    @property
    def sha256(self) -> str:
        return digest(canonical_contract_json(self.data))


def admit(value: object, *, run_id: str | None = None) -> Admitted:
    try:
        validate(value, load_schema(SCHEMA, "experiment.v2"))
    except InvalidStructuredOutput as exc:
        code = Code.RANGE if isinstance(exc, SchemaViolation) and exc.keyword == "range" else Code.SCHEMA
        raise AdmissionRejected(code, str(exc)) from exc
    data = cast(Row, value)
    if not valid_uav_id(data["experiment_id"]) or (
        run_id is not None and (run_id != data["experiment_id"] or not valid_uav_id(run_id, ascii_only=True))
    ):
        raise AdmissionRejected(Code.IDENTIFIER, "Run and experiment IDs must agree")
    raw = POLICY.read_bytes()
    policy = json.loads(raw)
    if data["policy_ref"] != dict(id=policy["id"], sha256=digest(raw)):
        raise AdmissionRejected(Code.POLICY_HASH, "Unpinned admission policy")
    if data["verifier_ref"] != dict(id=VERIFIER_ID, sha256=verifier_sha256()):
        raise AdmissionRejected(Code.VERIFIER, "Unpinned verifier")
    sim, env = data["simulator"], data["environment"]
    release = json.loads(RELEASE.read_bytes())
    if (
        sim["release_id"] != policy["release_id"]
        or release["id"] != sim["release_id"]
        or sim["release_sha256"] != policy["release_sha256"]
        or release["sha256"] != sim["release_sha256"]
        or digest(canonical_contract_json(release["files"])) != release["sha256"]
    ):
        raise AdmissionRejected(Code.RELEASE, "Unpinned release")
    name = sim["vehicle_id"]
    if name not in policy["vehicles"]:
        raise AdmissionRejected(Code.VEHICLE, "Unknown vehicle")
    path = VEHICLES / f"{name}.json"
    avs = path.read_bytes()
    if (
        digest(avs) != sim["vehicle_sha256"]
        or {"path": str(path.relative_to(ROOT)), "sha256": digest(avs)} not in release["files"]
    ):
        raise AdmissionRejected(Code.VEHICLE, "Unpinned AVS")
    if type(env["seed"]) is not int or math.hypot(env["north_mps"], env["east_mps"]) > policy["max_wind_mps"]:
        raise AdmissionRejected(Code.WIND, "Invalid seed or excessive mean wind")
    inp = data["inputs"]
    points = tuple(Waypoint(**p) for p in inp["waypoints"])
    for i, p in enumerate(points, 1):
        if math.hypot(p.north_m, p.east_m) > 250:
            raise AdmissionRejected(Code.GEOFENCE, f"Waypoint {i} exceeds the 250 m geofence")
    mission = MissionInputs(inp["takeoff_alt_m"], points, inp["cruise_speed_mps"], inp["home_tolerance_m"])
    prediction = estimate(mission, json.loads(avs))
    if prediction.seconds > policy["max_duration_s"]:
        raise AdmissionRejected(Code.DURATION, "Closed route exceeds simulated duration")
    if prediction.wh > prediction.capacity_wh * (1 - policy["min_reserve_pct"] / 100):
        raise AdmissionRejected(Code.RESERVE, "Closed route leaves insufficient battery reserve")
    return Admitted(data, mission, prediction, policy["max_duration_s"])
