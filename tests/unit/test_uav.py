import asyncio
import hashlib
import json
import math
import subprocess
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import pytest

from aeroforge.application.uav_admission import AdmissionRejected, RejectionCode, admit
from aeroforge.uav_runner import runner as runner_module
from aeroforge.uav_runner.runner import run_experiment

POLICY_PATH = Path(__file__).resolve().parents[2] / "policies/uav.v1.json"


def proposal():
    policy_bytes = POLICY_PATH.read_bytes()
    policy = json.loads(policy_bytes)
    return {
        "experiment_id": "experiment-α",
        "simulator": {
            "px4_release": policy["px4_release"],
            "image_digest": policy["allowed_image_digest"],
            "world_sha256": policy["world_sha256"],
        },
        "mission_profile": "takeoff_navigate_rth_land.v1",
        "inputs": {
            "takeoff_alt_m": 5,
            "waypoints": [{"north_m": 150, "east_m": -200}, {"north_m": 0, "east_m": 0}],
            "cruise_speed_mps": 3,
            "home_tolerance_m": 1.5,
        },
        "policy_ref": {"id": policy["id"], "sha256": hashlib.sha256(policy_bytes).hexdigest()},
        "verifier_ref": {"id": "uav.verifier.v1", "sha256": "b" * 64},
    }


def test_admission_and_canonical_contract():
    raw = proposal()
    experiment = admit(dict(reversed(list(raw.items()))))
    canonical = json.dumps(raw, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    assert experiment.contract.canonical_json() == canonical
    assert experiment.contract.sha256 == hashlib.sha256(canonical).hexdigest()
    assert experiment.policy.world == "default"
    assert experiment.policy.max_duration_s == 300
    raw["inputs"]["waypoints"].clear()
    assert len(experiment.contract.inputs.waypoints) == 2


@pytest.mark.parametrize(("path", "value", "reason"), [
    (("inputs", "takeoff_alt_m"), 31, RejectionCode.RANGE),
    (("inputs", "takeoff_alt_m"), True, RejectionCode.SCHEMA),
    (("inputs", "cruise_speed_mps"), float("nan"), RejectionCode.RANGE),
    (("inputs", "cruise_speed_mps"), 0, RejectionCode.RANGE),
    (("inputs", "home_tolerance_m"), 0.49, RejectionCode.RANGE),
    (("inputs", "waypoints"), [], RejectionCode.SCHEMA),
    (("inputs", "waypoints", 0, "north_m"), 201, RejectionCode.RANGE),
    (("inputs", "waypoints", 0, "north_m"), 151, RejectionCode.GEOFENCE),
    (("simulator", "image_digest"), "sha256:" + "c" * 64, RejectionCode.IMAGE_DIGEST),
    (("simulator", "image_digest"), "anything", RejectionCode.SCHEMA),
    (("simulator", "px4_release"), "unapproved", RejectionCode.PX4_RELEASE),
    (("simulator", "world_sha256"), "a" * 64, RejectionCode.WORLD),
    (("policy_ref", "sha256"), "f" * 64, RejectionCode.POLICY_HASH),
    (("policy_ref", "id"), "unapproved", RejectionCode.POLICY_ID),
    (("mission_profile",), "unknown.v1", RejectionCode.PROFILE),
    (("max_duration_s",), 12345, RejectionCode.SCHEMA),
    (("inputs", "thresholds"), {"arrival_m": 20}, RejectionCode.SCHEMA),
])
def test_rejections(path, value, reason):
    raw = proposal()
    node = raw
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    with pytest.raises(AdmissionRejected) as error:
        admit(raw)
    assert error.value.code is reason


def test_hash_pins_exact_policy_bytes(tmp_path):
    changed = tmp_path / "policy.json"
    changed.write_bytes(POLICY_PATH.read_bytes() + b"\n")
    with pytest.raises(AdmissionRejected) as error:
        admit(proposal(), policy_path=changed)
    assert error.value.code is RejectionCode.POLICY_HASH


class FakeDrone:
    def __init__(self, *, fail=False, cancel=None):
        self.action = self.telemetry = self.core = self
        self.fail, self.cancel = fail, cancel
        self.calls = []
        self.home_position = SimpleNamespace(latitude_deg=47.4, longitude_deg=8.5, absolute_altitude_m=500)
        self.current_position = SimpleNamespace(**vars(self.home_position), relative_altitude_m=0)
        self.airborne = self.is_armed = False

    async def connect(self, *, system_address):
        assert system_address == "udpin://0.0.0.0:14540"
        self.calls.append("connect")

    async def connection_state(self):
        yield SimpleNamespace(is_connected=True)

    async def set_rate_position(self, hz):
        assert hz >= 5

    async def set_rate_position_velocity_ned(self, hz):
        assert hz >= 5

    async def arm(self):
        self.calls.append("arm")
        self.is_armed = True

    async def set_takeoff_altitude(self, altitude):
        self.altitude = altitude

    async def takeoff(self):
        self.calls.append("takeoff")
        self.airborne = True
        self.current_position = SimpleNamespace(
            latitude_deg=47.4, longitude_deg=8.5, absolute_altitude_m=500 + self.altitude,
            relative_altitude_m=self.altitude,
        )

    async def set_current_speed(self, speed):
        self.calls.append(("speed", speed))

    async def goto_location(self, lat, lon, altitude, yaw):
        self.calls.append(("goto", lat, lon, altitude))
        assert math.isnan(yaw)
        if self.fail:
            raise RuntimeError("fake navigation failure")
        if self.cancel is not None:
            self.cancel.touch()
            await asyncio.Future()
        await asyncio.sleep(0.22)
        self.current_position = SimpleNamespace(
            latitude_deg=lat, longitude_deg=lon, absolute_altitude_m=altitude, relative_altitude_m=altitude - 500,
        )

    async def return_to_launch(self):
        self.calls.append("return_to_launch")
        self.current_position = SimpleNamespace(**vars(self.home_position), relative_altitude_m=0)
        self.airborne = self.is_armed = False

    def __getattr__(self, name):
        ned = SimpleNamespace(north_m=0.0, east_m=0.0, down_m=-5.0)
        velocity = SimpleNamespace(north_m_s=0.0, east_m_s=0.0, down_m_s=0.0)
        values = {
            "position": lambda: self.current_position,
            "home": lambda: self.home_position,
            "health": lambda: SimpleNamespace(is_global_position_ok=True, is_home_position_ok=True),
            "position_velocity_ned": lambda: SimpleNamespace(position=ned, velocity=velocity),
            "landed_state": lambda: SimpleNamespace(name="IN_AIR" if self.airborne else "ON_GROUND"),
            "armed": lambda: self.is_armed,
            "in_air": lambda: self.airborne,
            "battery": lambda: SimpleNamespace(remaining_percent=0.8),
            "flight_mode": lambda: SimpleNamespace(name="HOLD"),
        }
        if name not in values:
            raise AttributeError(name)

        async def stream():
            while True:
                yield values[name]()
                await asyncio.sleep(0.01)

        return stream


class FakeDocker:
    cid = "c" * 64

    def __init__(self, digest, *, label="test-run", inspect_digest=True, start_times_out=False):
        self.digest = digest
        self.ref = f"local/px4@{digest}"
        self.label = label
        self.inspect_digest = inspect_digest
        self.start_times_out = start_times_out
        self.calls = []

    def __call__(self, args, timeout):
        assert timeout > 0
        self.calls.append(args)
        if args[0] == "ps":
            return ""
        if args[:2] == ["image", "ls"]:
            return f"local/other sha256:{'f' * 64}\nlocal/px4 {self.digest}"
        if args[:2] == ["image", "inspect"]:
            assert args[-1] == self.ref
            return json.dumps([self.ref] if self.inspect_digest else [])
        if args[0] == "run":
            assert args[:7] == ["run", "-t", "--rm", "-d", "--name", "af-sitl-test-run", "--label"]
            assert {"aeroforge.run=test-run", "aeroforge.token=7", "PX4_SIM_MODEL=gz_x500",
                    "PX4_GZ_WORLD=default", "GZ_IP=127.0.0.1", "HEADLESS=1", "host", "max-size=10m"} <= set(args)
            assert args[-1] == self.ref
            if self.start_times_out:
                Path(args[args.index("--cidfile") + 1]).write_text(self.cid)
                raise subprocess.TimeoutExpired(args, timeout)
            return self.cid
        if args[:2] == ["container", "inspect"]:
            assert args[-1] == self.cid
            return json.dumps([{
                "Id": self.cid, "Config": {"Labels": {"aeroforge.run": self.label, "aeroforge.token": "7"}},
            }])
        assert args == ["stop", "--time", "5", self.cid]
        return self.cid

    @property
    def stopped(self):
        return any(args[0] == "stop" for args in self.calls)


def run_fake(tmp_path, *, drone=None, stop_allowed=None, **docker_options):
    experiment = admit(proposal())
    docker = FakeDocker(experiment.contract.simulator.image_digest, **docker_options)
    drone = drone if drone is not None else FakeDrone()
    out = tmp_path / "out"
    manifest = asyncio.run(run_experiment(
        experiment, out, "test-run", 7, docker=docker, drone_factory=lambda: drone,
        lock_path=tmp_path / "host.lock", stop_allowed=stop_allowed,
    ))
    assert json.loads((out / "manifest.json").read_bytes()) == manifest
    assert manifest["status"] == "FINALIZED"
    assert manifest["run_id"] == "test-run"
    assert manifest["experiment_contract_sha256"] == experiment.contract.sha256
    assert manifest["policy_sha256"] == experiment.contract.policy_ref.sha256
    assert manifest["verifier_sha256"] == experiment.contract.verifier_ref.sha256
    assert manifest["simulator_image_digest"] == experiment.contract.simulator.image_digest
    assert isinstance(manifest["finalized_wall_time"], float)
    sources = sorted(Path(runner_module.__file__).parent.glob("*.py"))
    source = b"".join(f"{p.name}\0{p.stat().st_size}\0".encode() + p.read_bytes() for p in sources)
    assert manifest["runner_sha256"] == hashlib.sha256(source).hexdigest()
    assert {row["name"] for row in manifest["artifacts"]} == {
        "telemetry.jsonl", "events.jsonl", "ground_truth.json",
    }
    for row in manifest["artifacts"]:
        data = (out / row["name"]).read_bytes()
        assert row == {"name": row["name"], "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    assert sorted(path.name for path in out.iterdir() if path.name != "CANCEL") == [
        "events.jsonl", "ground_truth.json", "manifest.json", "telemetry.jsonl",
    ]
    return out, manifest, docker, drone


def json_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_runner_completed_with_telemetry_and_evidence(tmp_path):
    out, manifest, docker, drone = run_fake(tmp_path)
    assert manifest["lifecycle"] == "COMPLETED"
    assert docker.stopped
    assert drone.calls[:4] == ["connect", "arm", "takeoff", ("speed", 3)]
    goto, lat, lon, alt = drone.calls[4]
    assert goto == "goto" and lat > 47.4 and lon < 8.5 and alt == 505
    assert drone.calls[-1] == "return_to_launch"
    samples = json_lines(out / "telemetry.jsonl")
    assert len(samples) >= 3
    assert all(0 < second["t"] - first["t"] < 0.2 for first, second in pairwise(samples))
    assert set(samples[-1]) == {
        "t", "lat", "lon", "rel_alt", "north", "east", "down", "vx", "vy", "vz",
        "armed", "in_air", "flight_mode", "landed_state", "battery",
        "monotonic_s", "run_id", "experiment_contract_sha256",
    }
    assert any(sample["in_air"] is True and sample["rel_alt"] == 5 for sample in samples)
    assert samples[-1]["landed_state"] == "ON_GROUND" and samples[-1]["armed"] is False
    events = json_lines(out / "events.jsonl")
    assert all("monotonic_s" in row and "wall_time" in row for row in events)
    assert any(row["step"] == "start_container" and row.get("result") == docker.cid for row in events)
    assert events[-1]["step"] == "stop_container" and events[-1]["state"] == "end"
    ground = json.loads((out / "ground_truth.json").read_bytes())
    for row in [*samples, *events, ground]:
        assert row["run_id"] == manifest["run_id"]
        assert row["experiment_contract_sha256"] == manifest["experiment_contract_sha256"]
    assert ground["final_position"] == ground["home_position"]
    assert ground["distance_to_home_m"] == 0


@pytest.mark.parametrize(("outcome", "mode"), [
    ("CANCELLED", "cancel"),
    ("INTERRUPTED", "command_error"),
    ("INTERRUPTED", "docker_timeout"),
])
def test_runner_finalizes_after_failure_or_cancellation(tmp_path, outcome, mode):
    out, manifest, docker, _ = run_fake(
        tmp_path, drone=FakeDrone(
            fail=mode == "command_error", cancel=tmp_path / "out" / "CANCEL" if mode == "cancel" else None,
        ), start_times_out=mode == "docker_timeout",
    )
    assert manifest["lifecycle"] == outcome
    assert docker.stopped
    events = json_lines(out / "events.jsonl")
    failed_step = "start_container" if mode == "docker_timeout" else "waypoint_1"
    assert any(row["step"] == failed_step and row["state"] == "error" for row in events)


def test_existing_cancel_file_prevents_container_start(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "CANCEL").touch()
    _, manifest, docker, _ = run_fake(tmp_path)
    assert manifest["lifecycle"] == "CANCELLED"
    assert not docker.calls


def test_runner_refuses_to_stop_container_with_another_run_label(tmp_path):
    out, manifest, docker, _ = run_fake(tmp_path, label="another-run")
    assert manifest["lifecycle"] == "RECOVERY_FAILED"
    assert not docker.stopped
    assert "labels differ" in json_lines(out / "events.jsonl")[-1]["error"]


def test_runner_checks_current_lease_before_stop(tmp_path):
    calls = []

    def stop_allowed(owner, token):
        calls.append((owner, token))
        return len(calls) == 1

    _, manifest, docker, _ = run_fake(tmp_path, stop_allowed=stop_allowed)
    assert calls == [("test-run", 7)] * 2
    assert manifest["lifecycle"] == "RECOVERY_FAILED"
    assert not docker.stopped


def test_runner_requires_a_digest_match_from_docker_inspect(tmp_path):
    _, manifest, docker, _ = run_fake(tmp_path, inspect_digest=False)
    assert manifest["lifecycle"] == "INTERRUPTED"
    assert not any(args[0] == "run" for args in docker.calls)
