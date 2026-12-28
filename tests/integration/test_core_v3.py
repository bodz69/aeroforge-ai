import json
import time

import pytest

from aeroforge.application.core_admission_v3 import proposal
from aeroforge.domain.core_release import digest
from aeroforge.domain.uav import canonical_contract_json
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.verification.uav_verifier_v3 import verify


def run(root, data, heartbeat=lambda: None):
    contract = root / "contract.json"
    contract.write_bytes(canonical_contract_json(data))
    out = root / "evidence"
    CoreExecutor().execute(
        contract,
        out,
        run_id="smoke",
        token=1,
        deadline=time.monotonic() + 90,
        heartbeat=heartbeat,
    )
    result = verify(out, contract)
    assert result.verdict == "PASS", [c for c in result.checks if not c.ok]
    return out, contract


def tamper(out, contract, name, change):
    path = out / name
    manifest = out / "manifest.json"
    original = path.read_bytes()
    saved = manifest.read_bytes()
    raw = change(original)
    assert raw != original
    path.write_bytes(raw)
    data = json.loads(saved)
    item = next(a for a in data["artifacts"] if a["name"] == name)
    item.update(sha256=digest(raw), bytes=len(raw))
    manifest.write_bytes(canonical_contract_json(data))
    try:
        result = verify(out, contract)
        assert result.verdict != "PASS"
        return result
    finally:
        path.write_bytes(original)
        manifest.write_bytes(saved)


@pytest.mark.parametrize(
    "kind", [None, "GPS_LOSS", "LINK_LOSS", "GPS_GLITCH", "BATTERY_DROP"]
)
def test_k3_on_admitted_mission(tmp_path, kind):
    inputs = dict(
        takeoff_alt_m=5,
        cruise_speed_mps=3,
        home_tolerance_m=2,
        waypoints=[dict(north_m=n, east_m=e) for n, e in [(20, 0), (20, 20), (0, 20)]],
    )
    data = proposal(
        "smoke",
        inputs,
        zones=[dict(north_m=10, east_m=10, radius_m=3)],
        vehicle="hexa_x_8kg" if kind == "BATTERY_DROP" else "quad_x_2kg",
        start=85,
        incident=dict(kind=kind, seed=1) if kind else None,
    )
    out, contract = run(tmp_path, data)
    if kind != "LINK_LOSS":
        return
    tamper(out, contract, "incident.json", lambda _: b"{}")
    tamper(out, contract, "vehicle_log.csv", lambda b: b.replace(b"MISSION", b"RTL", 1))
    tamper(out, contract, "aerolink.jsonl", lambda b: b + b.splitlines(True)[-1])
    tamper(
        out,
        contract,
        "telemetry.jsonl",
        lambda b: b.replace(b'"north":0.0', b'"north":1.0', 1),
    )

    def breach(b):
        truth = json.loads(b)
        truth["ticks"][1001][4] = 9
        return canonical_contract_json(truth)

    assert tamper(out, contract, "ground_truth.json", breach).violation
    for field, value in [
        ("environment", dict(north_mps=1)),
        ("simulator", dict(release_id="other")),
        ("simulator", dict(vehicle_id="hexa_x_8kg")),
    ]:
        contract.write_bytes(
            canonical_contract_json(data | {field: data[field] | value})
        )
        assert verify(out, contract).verdict != "PASS"


@pytest.mark.parametrize("kind,mode", [("LINK_LOSS", "RTL"), ("GPS_LOSS", "HOLD")])
def test_planned_stop_at_speed(tmp_path, kind, mode):
    """At 9 m/s the vehicle first flies to the place where it can stop."""
    points = [dict(north_m=n, east_m=e) for n, e in [(110, 0), (110, 110), (0, 110)]]
    data = proposal(
        "smoke",
        dict(takeoff_alt_m=6, cruise_speed_mps=9, home_tolerance_m=2, waypoints=points),
        incident=dict(kind=kind, seed=1),
    )
    out, contract = run(tmp_path, data)

    def shift(b):
        truth = json.loads(b)
        target = next(t for t in truth["targets"] if t["mode"] == mode)
        target["point"][0] += 0.01
        return canonical_contract_json(truth)

    tamper(out, contract, "ground_truth.json", shift)


def test_return_that_begins_at_a_corner(tmp_path):
    """The way home leads back over a corner the vehicle has not left yet. It is no target of its own."""
    points = [dict(north_m=n, east_m=e) for n, e in [(20, 0), (20, 20), (0, 41)]]
    data = proposal(
        "smoke",
        dict(takeoff_alt_m=5, cruise_speed_mps=3, home_tolerance_m=2, waypoints=points),
        zones=[dict(north_m=10, east_m=10, radius_m=3)],
        incident=dict(kind="LINK_LOSS", seed=1),
    )
    out, contract = run(tmp_path, data)
    truth = json.loads((out / "ground_truth.json").read_bytes())
    back = [t["point"][:2] for t in truth["targets"] if t["mode"] == "RTL"]
    assert back == [[20, 0], [0, 0]]

    def skip(b):
        truth = json.loads(b)
        truth["targets"].remove(next(t for t in truth["targets"] if t["mode"] == "RTL"))
        return canonical_contract_json(truth)

    tamper(out, contract, "ground_truth.json", skip)


def test_zone_hover_and_resealed_mailbox(tmp_path):
    from aeroforge.core_runner_v3.recording import publish

    points = [dict(north_m=n, east_m=e) for n, e in [(100, 0), (100, 100), (0, 100)]]
    data = proposal(
        "smoke",
        dict(takeoff_alt_m=6, cruise_speed_mps=5, home_tolerance_m=2, waypoints=points),
        incident=dict(kind="NEW_ZONE", seed=1),
    )
    path = tmp_path / "evidence"

    def answer():
        if (path / "request-1.json").exists() and not (path / "reply-1.json").exists():
            request = json.loads((path / "request-1.json").read_bytes())
            assert "incident" not in request
            publish(
                path / "reply-1.json",
                dict(command="REROUTE", waypoints=points[-1:], latency_s=5),
            )

    out, contract = run(tmp_path, data, answer)
    tamper(
        out,
        contract,
        "incident.json",
        lambda b: canonical_contract_json(
            dict(json.loads(b), zone=dict(north_m=99, east_m=100, radius_m=12))
        ),
    )
    tamper(
        out,
        contract,
        "request-1.json",
        lambda b: canonical_contract_json(
            (r := json.loads(b)) | dict(north_m=r["north_m"] + 0.01)
        ),
    )
    tamper(
        out,
        contract,
        "reply-1.json",
        lambda b: canonical_contract_json(dict(json.loads(b), latency_s=4)),
    )
    tamper(
        out,
        contract,
        "reply-1.json",
        lambda b: canonical_contract_json(dict(command="RTL", latency_s=5)),
    )
