"""Independent synthetic evidence, including attacks with recomputed file hashes."""

import json
import zlib
from pathlib import Path

import pytest

from aeroforge.application.core_admission import admit, proposal
from aeroforge.application.uav_admission import AdmissionRejected
from aeroforge.domain.core_release import (
    POLICY,
    ROOT,
    check_release,
    digest,
    pinned_runner_hash,
)
from aeroforge.domain.uav import canonical_contract_json as encode
from aeroforge.verification.uav_verifier_v2 import ARTIFACTS, verify

INPUTS = dict(
    takeoff_alt_m=8,
    waypoints=[dict(north_m=10, east_m=0)],
    cruise_speed_mps=3,
    home_tolerance_m=2,
)


def test_pin_and_schema():
    policy = json.loads(POLICY.read_bytes())
    check_release(policy["release_id"], policy["release_sha256"])
    with pytest.raises(ValueError):
        check_release(policy["release_id"], "0" * 64)
    a, b = [
        json.loads((ROOT / f"contracts/uav/experiment.v{v}.json").read_bytes())[
            "properties"
        ]
        for v in (1, 2)
    ]
    for key in ("mission_profile", "inputs"):
        assert a[key] == b[key]


@pytest.mark.parametrize(
    "field,value",
    [
        ("environment", {"north_mps": 5, "east_mps": 4}),
        ("environment", {"faults": []}),
        ("simulator", {"release_sha256": "0" * 64}),
        ("simulator", {"vehicle_id": "hexa_x_8kg"}),
        ("inputs", {"waypoints": [dict(north_m=200, east_m=200)]}),
        ("inputs", {"waypoints": [dict(north_m=200, east_m=0)], "cruise_speed_mps": 1}),
    ],
)
def test_refusal(field, value):
    data = proposal("run", INPUTS.copy())
    data[field].update(value)
    with pytest.raises(AdmissionRejected):
        admit(data)


def seal(out, manifest):
    manifest["artifacts"] = []
    for name in ARTIFACTS:
        raw = (out / name).read_bytes()
        manifest["artifacts"].append(
            dict(name=name, sha256=digest(raw), bytes=len(raw))
        )
    (out / "manifest.json").write_bytes(encode(manifest))


def evidence(root: Path, run: str):
    root.mkdir()
    data = proposal(run, INPUTS)
    exp = admit(data)
    (root / "contract.json").write_bytes(encode(data))
    out = root / "evidence"
    out.mkdir()
    identity = dict(run_id=run, experiment_contract_sha256=exp.sha256)
    stamp = dict(
        **identity, simulator=data["simulator"], environment=data["environment"]
    )
    manifest = dict(
        **stamp,
        status="FINALIZED",
        lifecycle="COMPLETED",
        finalized_wall_time=101,
        policy_sha256=data["policy_ref"]["sha256"],
        verifier_sha256=data["verifier_ref"]["sha256"],
        runner_sha256=pinned_runner_hash(),
        fencing_token=1,
    )
    frames, events, samples, truth = [], [], [], []
    seq = [0, 0]

    def send(kind, body):
        side = int(kind not in ("HEARTBEAT", "COMMAND"))
        frame = dict(version=1, seq=seq[side], sim_s=t, type=kind, body=body)
        frames.append(dict(frame, crc32=zlib.crc32(encode(frame))))
        seq[side] += 1

    for idx in range(121):
        t = idx / 10
        if idx % 10 == 0:
            send("HEARTBEAT", {})
        if idx == 0:
            for command in ("UPLOAD_MISSION", "ARM", "START"):
                body = dict(command=command)
                if command == "UPLOAD_MISSION":
                    body.update(inputs=INPUTS)
                send("COMMAND", body)
                send("ACK", dict(seq=seq[0] - 1, result="accepted"))
        for step, start, end in [
            ("run", 0, 120),
            ("takeoff", 1, 30),
            ("waypoint_1", 30, 60),
            ("return_to_launch", 60, 119),
            ("MODE_LAND", 95, -1),
        ]:
            if idx in (start, end):
                events.append(
                    dict(
                        **identity,
                        step=step,
                        state="start" if idx == start else "end",
                        sim_s=t,
                        wall_time=100,
                    )
                )
                send("EVENT", events[-1])
        air = 1 <= idx < 110
        n = 10 if 40 < idx < 60 else 0
        h = 8 if air else 0
        truth.append([t, n, 0, h])
        samples.append(
            dict(
                **identity,
                sim_s=t,
                vx=0,
                vy=0,
                core_mode="LAND" if idx >= 95 else "MISSION",
                north=n,
                east=0,
                rel_alt=h,
                lat=0,
                lon=0,
                armed=air,
                in_air=air,
                flight_mode="RETURN_TO_LAUNCH" if idx >= 60 else "MISSION",
                landed_state="IN_AIR" if air else "ON_GROUND",
            )
        )
        send("TELEMETRY", samples[-1])
    ticks = [[0, 0, 0, 0] for _ in range(4801)]
    for row in samples:
        ticks[round(row["sim_s"] * 400)][0] = row["north"]
    ground = dict(**stamp, samples=truth, horizontal=ticks)
    for name, rows in zip(ARTIFACTS, (samples, events, [ground], frames), strict=True):
        (out / name).write_bytes(b"".join(encode(r) + b"\n" for r in rows))
    seal(out, manifest)
    return out, manifest


def test_tampering(tmp_path):
    a, manifest = evidence(tmp_path / "a", "a")
    b, _ = evidence(tmp_path / "b", "b")
    contract = a.parent / "contract.json"
    assert verify(a, contract).verdict == "PASS"
    assert verify(b, contract).verdict == "FAIL"
    for key, field, value in [
        ("simulator", "release_sha256", "1" * 64),
        ("simulator", "vehicle_id", "hexa_x_8kg"),
        ("environment", "north_mps", 1),
    ]:
        seal(a, {**manifest, key: {**manifest[key], field: value}})
        assert verify(a, contract).verdict == "FAIL"
    for name in ("telemetry.jsonl", "aerolink.jsonl"):
        path = a / name
        raw = path.read_bytes()
        if name.startswith("telemetry"):
            path.write_bytes(raw.replace(b'"north":10', b'"north":11', 1))
        else:
            path.write_bytes(raw + raw.splitlines()[-1] + b"\n")
        seal(a, manifest)
        assert verify(a, contract).verdict == "FAIL"
        path.write_bytes(raw)


def test_stale_release_detects_modified_installed_file(tmp_path, monkeypatch):
    from aeroforge.domain import core_release

    release = json.loads(core_release.RELEASE.read_bytes())
    for entry in release["files"]:
        path = tmp_path / entry["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / entry["path"]).read_bytes())
    original = core_release.inventory
    monkeypatch.setattr(core_release, "inventory", lambda: original(tmp_path))
    check_release(release["id"], release["sha256"])
    (tmp_path / "src/aeroforge/core/sim6/model.py").write_bytes(b"changed")
    with pytest.raises(ValueError):
        check_release(release["id"], release["sha256"])


@pytest.mark.parametrize(
    "distance,speed,expected", [(2, 4, "PASS"), (2.001, 4, "FAIL"), (2, 4.001, "FAIL")]
)
def test_tracking_between_samples(tmp_path, distance, speed, expected):
    out, manifest = evidence(tmp_path / "a", "a")
    path = out / "ground_truth.json"
    truth = json.loads(path.read_bytes())
    ticks = truth["horizontal"]
    ticks[1199] = ticks[3801] = [0, 22, 50, 0]  # outside the window
    ticks[1201] = [10 + distance, 0, 0.6 * speed, 0.8 * speed]
    path.write_bytes(encode(truth))
    seal(out, manifest)
    result = verify(out, out.parent / "contract.json")
    assert result.verdict == expected
    maxima = {c.name: c.detail for c in result.checks}
    assert float(maxima["max_ground_speed_mps"]) == pytest.approx(speed)
    assert float(maxima["max_route_distance_m"]) == pytest.approx(distance)


def test_finite_segments():
    from aeroforge.verification.uav_verifier_v2 import _distance

    assert _distance(3, 4, (0, 0), (0, 0)) == 5
    assert _distance(7, 1, (0, 0), (8, 6)) == pytest.approx(3.4)
    assert _distance(11, 10, (0, 0), (8, 6)) == 5
