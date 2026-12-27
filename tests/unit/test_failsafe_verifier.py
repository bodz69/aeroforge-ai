"""Negative controls for the independent K3 evidence reader."""

import json
from pathlib import Path

from aeroforge.core.params import default_params, verified_json
from aeroforge.verification.failsafe_verifier import verify


def test_messages() -> None:
    messages = verified_json("messages.v1.json")["messages"]
    link = {"LINK_FRAME", "LINK_STALE", "LINK_MODE", "LINK_MISSION", "LINK_PROTECTED"}
    assert link <= messages.keys() and len(messages.keys() - link) == 29
    for m in messages.values():
        assert m["en"] and m["vi"] and m["en"] != m["vi"]
        assert m["severity"] in ("ERROR", "WARNING", "INFO")


def test_denied_requires_real_stationary_evidence(tmp_path: Path) -> None:
    def save(stem: str, data: object) -> None:
        (tmp_path / (stem + ".json")).write_text(json.dumps(data))

    save(
        "case",
        dict(
            kind="ARM",
            action="IMU",
            peak_radius=0,
            peak_motor=0,
            peak_alt=0,
            params=default_params() | dict(GF_RADIUS_M=40),
            health=dict(
                GPS=True,
                HOME=True,
                IMU=False,
                LINK=True,
                BAT=True,
                MAG=True,
                SATS=12,
                PCT=100,
            ),
        ),
    )
    save("events", [dict(t=0, id="ARM_IMU")])
    save("faults", [])
    assert verify(tmp_path)["verdict"] == "FAIL"
    samples = [
        dict(
            t=i / 10,
            n=0,
            e=0,
            h=0,
            armed=False,
            ground=True,
            cmd=0,
            omega=0,
            target=[0] * 3,
        )
        for i in range(11)
    ]
    save("truth", samples)
    assert verify(tmp_path)["verdict"] == "PASS"
    for field, value in (
        ("omega", 1),
        ("cmd", 0.1),
        ("h", 0.01),
        ("n", 41),
        ("t", 0.91),
        ("n", float("nan")),
    ):
        save("truth", samples[:5] + [samples[5] | {field: value}] + samples[6:])
        assert verify(tmp_path)["verdict"] == "FAIL"
    save("truth", samples)
    for message in ("ARM_GPS", "IMU unstable"):
        save("events", [dict(t=0, id=message)])
        assert verify(tmp_path)["verdict"] == "FAIL"
