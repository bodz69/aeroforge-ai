"""Recompute UAV mission results from finalized, contract-bound evidence."""

import hashlib
import json
import math
import os
import re
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from pathlib import Path
from tempfile import mkstemp
from typing import Any, Literal, TypeGuard

from aeroforge.application.uav_admission import AdmissionRejected, admit
from aeroforge.domain.uav import ExperimentContract, canonical_contract_json, valid_uav_id

DEFAULT_POLICY = Path(__file__).resolve().parents[3] / "policies/uav_verifier.v1.json"
VERIFIER_ID = "uav.verifier.v1"
_ARTIFACTS = ("telemetry.jsonl", "events.jsonl", "ground_truth.json")
_SEQUENCE = ("takeoff", "waypoint_{n}", "return_to_launch", "landed_and_disarmed")
_THRESHOLD_NAMES = (
    "min_samples", "min_rate_hz", "max_gap_s", "takeoff_alt_tolerance_m", "waypoint_reach_m",
    "home_tolerance_cap_m", "max_alt_m", "geofence_m", "max_freshness_s",
)
_EARTH_RADIUS_M = 6_371_000
Verdict = Literal["PASS", "FAIL", "NOT_VERIFIED"]


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class VerificationResult:
    verdict: Verdict
    verifier_id: str
    verifier_sha256: str | None
    contract_sha256: str | None
    effective_thresholds: dict[str, float]
    checks: list[Check]


@dataclass
class _Assessment:
    verifier_sha256: str | None = None
    contract_sha256: str | None = None
    thresholds: dict[str, float] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)

    def check(self, name: str, ok: bool, detail: str) -> bool:
        self.checks.append(Check(name, ok, detail))
        return ok

    def result(self, *, incomplete: bool = False) -> VerificationResult:
        verdict: Verdict = "NOT_VERIFIED" if incomplete else "FAIL"
        if not incomplete and self.checks and all(check.ok for check in self.checks):
            verdict = "PASS"
        return VerificationResult(
            verdict, VERIFIER_ID, self.verifier_sha256, self.contract_sha256, self.thresholds, self.checks,
        )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _source_and_policy_hash(raw_policy: bytes) -> str:
    return _sha256(Path(__file__).read_bytes() + raw_policy)


def verifier_sha256(policy_path: Path = DEFAULT_POLICY) -> str:
    """Return the content hash to put in a new contract's verifier_ref."""
    return _source_and_policy_hash(policy_path.read_bytes())


class _UnreadableEvidence(ValueError):
    pass


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    mapping: dict[str, Any] = {}
    for key, value in pairs:
        if key in mapping:
            raise _UnreadableEvidence(f"Duplicate JSON key {key!r}")
        mapping[key] = value
    return mapping


def _invalid_constant(token: str) -> None:
    raise _UnreadableEvidence(f"Invalid JSON constant {token}")


def _object(raw: bytes) -> dict[str, Any]:
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    if not isinstance(data, dict):
        raise _UnreadableEvidence("Expected a JSON object")
    return data


def _number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _optional_number(value: object, name: str) -> float | None:
    return None if value is None else _number(value, name)


def _coordinates(row: dict[str, Any], first: str, second: str) -> tuple[float, float] | None:
    x, y = (_optional_number(row.get(key), key) for key in (first, second))
    return None if x is None or y is None else (x, y)


def _thresholds(policy: dict[str, Any]) -> dict[str, float]:
    if policy.get("id") != VERIFIER_ID or policy.get("required_sequence") != list(_SEQUENCE):
        raise ValueError("Unsupported verifier policy or mission sequence")
    values = {name: _number(policy[name], name) for name in _THRESHOLD_NAMES}
    if any(value <= 0 for value in values.values()) or not values["min_samples"].is_integer():
        raise ValueError("Verifier thresholds must be positive and min_samples must be an integer")
    return values


def _is_hash(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _artifact_integrity(manifest: dict[str, Any], raw: dict[str, bytes], report: _Assessment) -> bool:
    rows = manifest.get("artifacts")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return report.check("artifact_inventory", False, "Manifest must list the three flight artifacts")
    names = [row.get("name") for row in rows]
    if not report.check(
        "artifact_inventory", len(names) == len(raw) and all(name in names for name in raw),
        "Manifest must list each flight artifact exactly once",
    ):
        return False
    valid = []
    for row in rows:
        name = row["name"]
        payload = raw[name]
        valid.append(report.check(
            f"integrity:{name}",
            row.get("sha256") == _sha256(payload)
            and type(row.get("bytes")) is int and row["bytes"] == len(payload),
            f"Artifact SHA-256 and size in bytes ({len(payload)})",
        ))
    return all(valid)


def _bindings(
    report: _Assessment, manifest: dict[str, Any], contract: ExperimentContract,
    verifier_sha: str, allowed_image: str,
) -> None:
    report.check(
        "contract_binding", manifest.get("experiment_contract_sha256") == contract.sha256,
        "Canonical contract SHA-256",
    )
    report.check(
        "policy_binding", manifest.get("policy_sha256") == contract.policy_ref.sha256,
        "Pinned admission policy SHA-256",
    )
    report.check(
        "verifier_binding",
        contract.verifier_ref.id == VERIFIER_ID
        and manifest.get("verifier_sha256") == contract.verifier_ref.sha256 == verifier_sha,
        "Contract binds this verifier source and policy",
    )
    report.check(
        "simulator_image", manifest.get("simulator_image_digest") == allowed_image == contract.simulator.image_digest,
        "Image digest matches the admission policy and contract",
    )
    report.check("runner_reference", _is_hash(manifest.get("runner_sha256")), "Runner SHA-256 is recorded")


@dataclass(frozen=True)
class _Event:
    step: str
    state: str
    monotonic_s: float
    wall_time: float


def _event(row: dict[str, Any]) -> _Event:
    step, state = row.get("step"), row.get("state")
    if not isinstance(step, str) or not step or not isinstance(state, str) or state not in ("start", "end", "error"):
        raise ValueError("Invalid event step or state")
    return _Event(step, state, _number(row.get("monotonic_s"), "event clock"), _number(row.get("wall_time"), "wall time"))


@dataclass(frozen=True)
class _Sample:
    t: float
    monotonic_s: float
    local: tuple[float, float] | None
    gps: tuple[float, float] | None
    altitude: float | None
    armed: object
    in_air: object
    mode: object
    landed_state: object

    @property
    def positioned(self) -> bool:
        return self.local is not None and self.gps is not None and self.altitude is not None

    @property
    def airborne(self) -> bool:
        return self.in_air is True and self.armed is True

    @property
    def grounded(self) -> bool:
        return self.in_air is False and self.landed_state == "ON_GROUND"

    @property
    def landed_and_disarmed(self) -> bool:
        return self.grounded and self.armed is False


def _sample(row: dict[str, Any]) -> _Sample:
    t = _number(row.get("t"), "telemetry t")
    clock = _number(row.get("monotonic_s"), "telemetry clock")
    gps = _coordinates(row, "lat", "lon")
    if gps is not None and (abs(gps[0]) > 90 or abs(gps[1]) > 180):
        raise ValueError("Telemetry latitude or longitude is out of range")
    return _Sample(
        t, clock, _coordinates(row, "north", "east"), gps, _optional_number(row.get("rel_alt"), "rel_alt"),
        row.get("armed"), row.get("in_air"), row.get("flight_mode"), row.get("landed_state"),
    )


def _windows(
    events: list[_Event], mission_steps: list[str], report: _Assessment,
) -> dict[str, tuple[float, float]]:
    mission = [
        event for event in events
        if event.step in mission_steps or event.step.startswith("waypoint_")
    ]
    expected = [(step, state) for step in mission_steps for state in ("start", "end")]
    if not report.check(
        "event_sequence",
        [(event.step, event.state) for event in mission] == expected
        and all(event.state != "error" for event in events),
        "Expected ordered start/end pairs for " + ", ".join(mission_steps),
    ):
        return {}
    return {
        start.step: (start.monotonic_s, end.monotonic_s)
        for start, end in zip(mission[::2], mission[1::2], strict=True)
    }


def _timing(samples: list[_Sample], events: list[_Event], finalized: float, report: _Assessment) -> None:
    first, last = samples[0], samples[-1]
    first_event, last_event = events[0], events[-1]
    gaps = [b.t - a.t for a, b in pairwise(samples)]
    origin = first.monotonic_s - first.t
    max_gap = max(gaps, default=0.0)
    rate = len(gaps) / (last.t - first.t) if last.t > first.t else 0.0
    positioned = sum(sample.positioned for sample in samples)
    report.check("min_samples", positioned >= report.thresholds["min_samples"], f"{positioned} positioned samples")
    report.check(
        "telemetry_monotonic",
        first.t >= 0 and all(gap > 0 for gap in gaps)
        and all(b.monotonic_s > a.monotonic_s for a, b in pairwise(samples))
        and all(math.isclose(s.monotonic_s - s.t, origin, rel_tol=0, abs_tol=1e-6) for s in samples),
        "Telemetry timestamps increase on one monotonic clock",
    )
    report.check("telemetry_rate", rate >= report.thresholds["min_rate_hz"], f"{rate:.3f} Hz")
    report.check("telemetry_gaps", max_gap <= report.thresholds["max_gap_s"], f"Largest gap {max_gap:.3f} s")
    report.check(
        "event_timing",
        first_event.wall_time > 0
        and first_event.monotonic_s <= first.monotonic_s <= last.monotonic_s <= last_event.monotonic_s
        and all(b.monotonic_s > a.monotonic_s and b.wall_time >= a.wall_time for a, b in pairwise(events))
        and all(abs((event.wall_time - first_event.wall_time) - (event.monotonic_s - first_event.monotonic_s))
                <= report.thresholds["max_gap_s"] for event in events),
        "Event clocks agree and bracket the telemetry",
    )
    telemetry_wall = last_event.wall_time - (last_event.monotonic_s - last.monotonic_s)
    age = finalized - telemetry_wall
    report.check(
        "freshness", last_event.wall_time <= finalized and 0 <= age <= report.thresholds["max_freshness_s"],
        f"Finalization was {age:.3f} s after the last sample, using the event wall clock",
    )


def _distance(position: _Sample, home: _Sample) -> float:
    distances = []
    if position.local is not None and home.local is not None:
        distances.append(math.dist(position.local, home.local))
    if position.gps is not None and home.gps is not None:
        lat, lon = map(math.radians, position.gps)
        home_lat, home_lon = map(math.radians, home.gps)
        a = math.sin((lat - home_lat) / 2) ** 2
        a += math.cos(lat) * math.cos(home_lat) * math.sin((lon - home_lon) / 2) ** 2
        distances.append(2 * _EARTH_RADIUS_M * math.asin(math.sqrt(min(1, a))))
    return max(distances, default=0.0)


def _flight(
    samples: list[_Sample], windows: dict[str, tuple[float, float]], contract: ExperimentContract, report: _Assessment,
) -> None:
    thresholds = report.thresholds
    takeoff_start, _ = windows["takeoff"]
    home = next((s for s in samples if s.monotonic_s < takeoff_start and s.positioned and s.grounded), None)
    if not report.check("home_position", home is not None, "Grounded telemetry before takeoff establishes home"):
        return
    assert home is not None and home.local is not None
    first_positioned = next(index for index, sample in enumerate(samples) if sample.positioned)
    report.check(
        "position_coverage", all(s.positioned for s in samples[first_positioned:]),
        "Complete position and altitude after the startup samples",
    )
    peak = max(s.altitude for s in samples if s.altitude is not None)
    farthest = max(_distance(s, home) for s in samples)
    report.check("max_altitude", peak <= thresholds["max_alt_m"], f"Peak relative altitude {peak:.3f} m")
    report.check("geofence", farthest <= thresholds["geofence_m"], f"Farthest distance from home {farthest:.3f} m")

    def phase(step: str) -> list[_Sample]:
        start, end = windows[step]
        return [sample for sample in samples if start <= sample.monotonic_s <= end]

    took_off = any(
        s.airborne and s.altitude is not None
        and abs(s.altitude - contract.inputs.takeoff_alt_m) <= thresholds["takeoff_alt_tolerance_m"]
        for s in phase("takeoff")
    )
    report.check("takeoff", took_off, f"Airborne at the requested {contract.inputs.takeoff_alt_m} m in takeoff phase")
    for index, waypoint in enumerate(contract.inputs.waypoints, 1):
        step = f"waypoint_{index}"
        target = (home.local[0] + waypoint.north_m, home.local[1] + waypoint.east_m)
        nearest = min(
            (math.dist(s.local, target) for s in phase(step) if s.airborne and s.local is not None),
            default=math.inf,
        )
        report.check(step, nearest <= thresholds["waypoint_reach_m"], f"Closest airborne sample {nearest:.3f} m")

    rtl = phase("return_to_launch")
    active = next((s for s in rtl if s.airborne and s.mode == "RETURN_TO_LAUNCH"), None)
    report.check("return_to_launch", active is not None, "PX4 RTL mode observed while airborne after the waypoints")
    final = samples[-1]
    landed = active is not None and any(
        s.monotonic_s > active.monotonic_s and s.landed_and_disarmed for s in rtl
    )
    report.check("landed_and_disarmed", landed and final.landed_and_disarmed, "Touchdown in RTL and disarmed at end")
    distance = _distance(final, home)
    report.check(
        "return_home", final.positioned and distance <= thresholds["home_tolerance_m"],
        f"Final distance {distance:.3f} m, effective tolerance {thresholds['home_tolerance_m']:.3f} m",
    )


def _evaluate(evidence_dir: Path, contract_path: Path, policy_path: Path, report: _Assessment) -> VerificationResult:
    try:
        raw_policy = policy_path.read_bytes()
        report.verifier_sha256 = _source_and_policy_hash(raw_policy)
        policy = _object(raw_policy)
        report.thresholds = _thresholds(policy)
        proposal = _object(contract_path.read_bytes())
        report.contract_sha256 = _sha256(canonical_contract_json(proposal))
        inputs = proposal.get("inputs")
        if isinstance(inputs, dict):
            requested = _optional_number(inputs.get("home_tolerance_m"), "home_tolerance_m")
            if requested is not None:
                report.thresholds["home_tolerance_m"] = min(requested, report.thresholds["home_tolerance_cap_m"])
    except (OSError, ValueError, KeyError, OverflowError, RecursionError) as exc:
        report.check("verification_inputs", False, str(exc))
        return report.result(incomplete=True)

    try:
        manifest = _object((evidence_dir / "manifest.json").read_bytes())
        if not report.check("finalization", manifest.get("status") == "FINALIZED", "Manifest must be FINALIZED"):
            return report.result(incomplete=True)
        if not report.check("lifecycle", manifest.get("lifecycle") == "COMPLETED", "Lifecycle must be COMPLETED"):
            return report.result(incomplete=True)
        raw = {name: (evidence_dir / name).read_bytes() for name in _ARTIFACTS}
        if not _artifact_integrity(manifest, raw, report):
            return report.result()

        experiment = admit(proposal)
        contract = experiment.contract
        assert report.verifier_sha256 is not None
        _bindings(report, manifest, contract, report.verifier_sha256, experiment.policy.allowed_image_digest)

        telemetry = [_object(line) for line in raw["telemetry.jsonl"].splitlines()]
        event_rows = [_object(line) for line in raw["events.jsonl"].splitlines()]
        ground_truth = _object(raw["ground_truth.json"])
        if not report.check("records_present", bool(telemetry and event_rows), "Telemetry and event records are required"):
            return report.result(incomplete=True)
        run_id = manifest.get("run_id")
        records = (*telemetry, *event_rows, ground_truth)
        report.check(
            "run_binding", isinstance(run_id, str) and valid_uav_id(run_id, ascii_only=True)
            and all(row.get("run_id") == run_id for row in records),
            "All artifact records match the manifest run ID",
        )
        contract_sha = contract.sha256
        report.check(
            "artifact_contract_binding",
            all(row.get("experiment_contract_sha256") == contract_sha for row in records),
            "All artifact records match the canonical contract",
        )

        events = [_event(row) for row in event_rows]
        takeoff, waypoint, rtl, _ = _SEQUENCE
        steps = [takeoff, *(waypoint.format(n=n) for n in range(1, len(contract.inputs.waypoints) + 1)), rtl]
        windows = _windows(events, steps, report)
        samples = [_sample(row) for row in telemetry]
        finalized = _number(manifest.get("finalized_wall_time"), "finalization time")
        _timing(samples, events, finalized, report)
        if windows:
            _flight(samples, windows, contract, report)
    except (OSError, UnicodeError, json.JSONDecodeError, _UnreadableEvidence, RecursionError) as exc:
        report.check("evidence_readable", False, str(exc))
        return report.result(incomplete=True)
    except AdmissionRejected as exc:
        report.check("contract_policy", False, f"{exc.code}: {exc}")
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        report.check("evidence_format", False, str(exc))
    return report.result()


def verify(
    evidence_dir: Path, contract_path: Path, policy_path: Path = DEFAULT_POLICY,
) -> VerificationResult:
    """Verify evidence and atomically publish verification.json beside its directory."""
    evidence_dir = evidence_dir.resolve()
    result = _evaluate(evidence_dir, contract_path, policy_path, _Assessment())
    output = evidence_dir.parent / "verification.json"
    if output in (contract_path.resolve(), policy_path.resolve()):
        raise ValueError(f"Verification output would overwrite an input file: {output}")
    fd, name = mkstemp(dir=output.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(asdict(result), stream, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return result
