"""Immutable experiment contracts and simulator ownership."""

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Literal


@dataclass(frozen=True)
class Simulator:
    px4_release: str
    image_digest: str
    world_sha256: str


@dataclass(frozen=True)
class Waypoint:
    north_m: float
    east_m: float


@dataclass(frozen=True)
class MissionInputs:
    takeoff_alt_m: float
    waypoints: tuple[Waypoint, ...]
    cruise_speed_mps: float
    home_tolerance_m: float


@dataclass(frozen=True)
class ContentRef:
    id: str
    sha256: str


@dataclass(frozen=True)
class ExperimentContract:
    experiment_id: str
    simulator: Simulator
    mission_profile: Literal["takeoff_navigate_rth_land.v1"]
    inputs: MissionInputs
    policy_ref: ContentRef
    verifier_ref: ContentRef

    def canonical_json(self) -> bytes:
        return json.dumps(
            asdict(self), sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json()).hexdigest()


@dataclass(frozen=True)
class SimulatorLease:
    resource: str
    owner: str
    container_name: str
    lease_until: float
    fencing_token: int


class SimulatorBusy(RuntimeError):
    """A simulator slot is currently occupied."""


class StaleSimulatorLease(RuntimeError):
    """The simulator slot is no longer held by this lease."""
