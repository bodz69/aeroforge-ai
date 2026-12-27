"""Independent offline evidence checks, with simulated flight clocks."""

import json
import math
import os
import zlib
from dataclasses import asdict, replace
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import cast

from aeroforge.application.core_admission import (
    VERIFIER_ID,
    VERIFIER_POLICY,
    Admitted,
    Row,
    admit,
    verifier_sha256,
)
from aeroforge.domain.core_release import digest, pinned_runner_hash
from aeroforge.domain.uav import (
    ExperimentContract,
    MissionInputs,
    canonical_contract_json,
)
from aeroforge.verification import uav_verifier as v1

ARTIFACTS = ("telemetry.jsonl", "events.jsonl", "ground_truth.json", "aerolink.jsonl")
type Verdict = v1.Verdict


def _require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def _frames(lines: bytes, mission: Row, samples: list[Row], events: list[Row]) -> None:
    ground = vehicle = i = j = command = 0
    pending: int | None = None
    last = 0.0
    heartbeat = -math.inf
    commands = [
        {"command": "UPLOAD_MISSION", "inputs": mission},
        {"command": "ARM"},
        {"command": "START"},
    ]
    for line in lines.splitlines():
        frame = v1._object(line)
        _require(canonical_contract_json(frame) == line, "Noncanonical AeroLink frame")
        crc = frame.pop("crc32")
        _require(
            type(crc) is int and zlib.crc32(canonical_contract_json(frame)) == crc,
            "AeroLink CRC",
        )
        _require(
            set(frame) == {"version", "seq", "sim_s", "type", "body"}
            and type(frame["version"]) is int
            and frame["version"] == 1,
            "Frame version or fields",
        )
        t = v1._number(frame["sim_s"], "frame time")
        kind, seq, body = frame["type"], frame["seq"], frame["body"]
        _require(
            t >= last and isinstance(body, dict) and type(seq) is int,
            "Frame clock or format",
        )
        last = t
        _require(pending is None or kind == "ACK", "Expected ACK")
        if t > 0.1 or (kind == "TELEMETRY" and body.get("armed")):
            _require(command == 3 and pending is None, "Flight before START")
        if kind in ("HEARTBEAT", "COMMAND"):
            _require(
                seq == ground and pending is None, "Ground sequence or missing ACK"
            )
            ground += 1
            if kind == "HEARTBEAT":
                _require(
                    body == {} and (seq == 0 or t - heartbeat <= 1), "Heartbeat gap"
                )
                heartbeat = t
            else:
                _require(
                    command < len(commands)
                    and canonical_contract_json(body)
                    == canonical_contract_json(commands[command])
                    and t - heartbeat <= 1,
                    "Unexpected command or payload",
                )
                pending = seq
                command += 1
        else:
            _require(seq == vehicle, "Vehicle sequence")
            vehicle += 1
            if kind == "ACK":
                _require(
                    pending is not None
                    and type(body.get("seq")) is int
                    and body == {"seq": pending, "result": "accepted"},
                    "ACK mismatch",
                )
                pending = None
            elif kind == "TELEMETRY":
                _require(
                    i < len(samples)
                    and canonical_contract_json(body)
                    == canonical_contract_json(samples[i])
                    and body["sim_s"] == t,
                    "Unmatched telemetry",
                )
                i += 1
            elif kind == "EVENT":
                _require(
                    j < len(events)
                    and canonical_contract_json(body)
                    == canonical_contract_json(events[j])
                    and body["sim_s"] == t,
                    "Unmatched event",
                )
                j += 1
            else:
                raise ValueError("Unknown AeroLink type")
    _require(
        command == 3
        and pending is None
        and i == len(samples)
        and j == len(events)
        and last - heartbeat <= 1,
        "Incomplete transcript",
    )


def flight_checks(
    telemetry: list[Row],
    events: list[Row],
    inputs: MissionInputs,
    report: v1._Assessment,
) -> None:
    """Adapt the two clocks at the boundary to the frozen pure flight functions."""
    policy = v1._object(VERIFIER_POLICY.read_bytes())
    _require(policy["id"] == VERIFIER_ID, "Wrong verifier policy")
    report.thresholds = v1._thresholds(dict(policy, id=v1.VERIFIER_ID))
    report.thresholds["home_tolerance_m"] = min(
        inputs.home_tolerance_m, report.thresholds["home_tolerance_cap_m"]
    )
    samples = [
        v1._sample(dict(r, t=r["sim_s"], monotonic_s=r["sim_s"])) for r in telemetry
    ]
    edges = [v1._event(dict(r, monotonic_s=r["sim_s"])) for r in events]
    steps = [
        "takeoff",
        *(f"waypoint_{i + 1}" for i in range(len(inputs.waypoints))),
        "return_to_launch",
    ]
    windows = v1._windows(edges, steps, report)
    gaps = [b.t - a.t for a, b in pairwise(samples)]
    elapsed = samples[-1].t - samples[0].t
    rate = len(gaps) / elapsed if elapsed > 0 else 0
    positioned = sum(s.positioned for s in samples)
    report.check(
        "min_samples",
        positioned >= report.thresholds["min_samples"],
        f"{positioned} positioned samples",
    )
    report.check(
        "telemetry_monotonic",
        samples[0].t >= 0 and all(g > 0 for g in gaps),
        "Simulation clock",
    )
    report.check(
        "telemetry_rate", rate >= report.thresholds["min_rate_hz"], f"{rate:.3f} Hz"
    )
    report.check(
        "telemetry_gaps",
        max(gaps, default=0) <= report.thresholds["max_gap_s"],
        "Simulation gaps",
    )
    report.check(
        "event_timing",
        0
        <= edges[0].monotonic_s
        <= samples[0].t
        <= samples[-1].t
        <= edges[-1].monotonic_s
        and all(a.monotonic_s <= b.monotonic_s for a, b in pairwise(edges)),
        "Ordered simulation events",
    )
    if windows:
        # The shared check reads only .inputs. Keep simulator metadata out of the adapter.
        from types import SimpleNamespace

        v1._flight(
            samples,
            windows,
            cast(ExperimentContract, SimpleNamespace(inputs=inputs)),
            report,
        )
        report.checks[:] = [
            replace(
                c, detail="Core RTL mode required while airborne after the waypoints"
            )
            if c.name == "return_to_launch"
            else c
            for c in report.checks
        ]


type Point = tuple[float, float]


def _distance(n: float, e: float, a: Point, b: Point) -> float:
    x, y = n - a[0], e - a[1]
    u, v = b[0] - a[0], b[1] - a[1]
    norm = u * u + v * v
    frac = max(0.0, min(1.0, (x * u + y * v) / norm)) if norm else 0.0
    return math.hypot(x - u * frac, y - v * frac)


def _tracking(
    ticks: list[list[float]],
    telemetry: list[Row],
    events: list[Row],
    inputs: MissionInputs,
    report: v1._Assessment,
) -> None:
    def index(row: Row) -> int:
        t = v1._number(row["sim_s"], "sim_s")
        i = round(t * 400)
        _require(0 <= i < len(ticks) and abs(i / 400 - t) < 1e-9, "Invalid truth clock")
        return i

    def edge(step: str, state: str) -> int:
        times = [index(r) for r in events if r["step"] == step and r["state"] == state]
        _require(len(times) == 1, f"Expected one {step} {state}")
        return times[0]

    start, end = edge("takeoff", "end"), edge("MODE_LAND", "start")
    _require(
        start <= edge("return_to_launch", "start") <= end, "Invalid navigation interval"
    )
    _require(
        index(telemetry[0]) == 0 and index(telemetry[-1]) == len(ticks) - 1,
        "Incomplete truth",
    )
    for row in telemetry:
        i = index(row)
        _require(
            ticks[i] == [row[k] for k in ("north", "east", "vx", "vy")],
            "Horizontal truth mismatch",
        )
    land = [index(r) for r in telemetry if r["core_mode"] == "LAND"]
    _require(bool(land) and land[0] == end, "Landing edge mismatch")
    route = [(0.0, 0.0), *((p.north_m, p.east_m) for p in inputs.waypoints), (0.0, 0.0)]
    segments = list(pairwise(route))
    deviation = speed = 0.0
    for tick in ticks[start : end + 1]:
        n, e, vn, ve = (v1._number(x, "horizontal truth") for x in tick)
        deviation = max(deviation, min(_distance(n, e, a, b) for a, b in segments))
        speed = max(speed, math.hypot(vn, ve))
    policy = v1._object(VERIFIER_POLICY.read_bytes())
    limit = policy["route_tolerance_m"]
    cap = inputs.cruise_speed_mps + policy["speed_allowance_mps"]
    report.thresholds.update(route_tolerance_m=limit, max_ground_speed_mps=cap)
    report.check("max_route_distance_m", deviation <= limit, str(deviation))
    report.check("max_ground_speed_mps", speed <= cap, str(speed))


def _evaluate(directory: Path, exp: Admitted, report: v1._Assessment) -> None:
    manifest = v1._object((directory / "manifest.json").read_bytes())
    _require(
        manifest["status"] == "FINALIZED" and manifest["lifecycle"] == "COMPLETED",
        "Incomplete flight",
    )
    raw = {name: (directory / name).read_bytes() for name in ARTIFACTS}
    if not v1._artifact_integrity(manifest, raw, report):
        return
    data = exp.data
    identity = dict(run_id=data["experiment_id"], experiment_contract_sha256=exp.sha256)
    bindings = dict(
        **identity, simulator=data["simulator"], environment=data["environment"]
    )
    _require(
        all(manifest[k] == val for k, val in bindings.items())
        and manifest["policy_sha256"] == data["policy_ref"]["sha256"]
        and manifest["verifier_sha256"] == report.verifier_sha256
        and manifest["runner_sha256"] == pinned_runner_hash()
        and type(manifest["fencing_token"]) is int
        and manifest["fencing_token"] > 0,
        "Manifest bindings",
    )
    telemetry, events = [
        [v1._object(line) for line in raw[name].splitlines()] for name in ARTIFACTS[:2]
    ]
    truth = v1._object(raw["ground_truth.json"])
    _require(
        bool(telemetry and events)
        and all(row[k] == v for row in telemetry + events for k, v in identity.items())
        and all(truth[k] == val for k, val in bindings.items()),
        "Run, contract or simulator binding",
    )
    _require(
        truth["samples"]
        == [[r["sim_s"], r["north"], r["east"], r["rel_alt"]] for r in telemetry],
        "Truth and telemetry disagree",
    )
    _frames(raw["aerolink.jsonl"], data["inputs"], telemetry, events)
    end = v1._number(events[-1]["wall_time"], "end time")
    age = v1._number(manifest["finalized_wall_time"], "finalization") - end
    flight_checks(telemetry, events, exp.inputs, report)
    _tracking(truth["horizontal"], telemetry, events, exp.inputs, report)
    report.check(
        "freshness",
        end > 0 and 0 <= age <= report.thresholds["max_freshness_s"],
        f"{age:.3f} s",
    )
    report.check(
        "duration",
        events[-1]["sim_s"] <= exp.max_duration_s,
        "Within simulated deadline",
    )


def verify(evidence_dir: Path, contract_path: Path) -> v1.VerificationResult:
    report = v1._Assessment()
    incomplete = False
    try:
        report.verifier_sha256 = verifier_sha256()
        data = v1._object(contract_path.read_bytes())
        report.contract_sha256 = digest(canonical_contract_json(data))
        _evaluate(evidence_dir, admit(data, run_id=data["experiment_id"]), report)
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        OverflowError,
        RecursionError,
    ) as exc:
        incomplete = isinstance(exc, OSError)
        report.check("evidence", False, str(exc))
    result = replace(report.result(incomplete=incomplete), verifier_id=VERIFIER_ID)
    path = evidence_dir.resolve().parent / "verification.json"
    if path == contract_path.resolve():
        raise ValueError("Output would overwrite contract")
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(asdict(result), stream, allow_nan=False, indent=2)
    os.replace(stream.name, path)
    return result
