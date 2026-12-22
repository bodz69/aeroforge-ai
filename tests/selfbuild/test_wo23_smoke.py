"""Fast checks only. Full campaigns always run separately under the pinned image."""

import json
from pathlib import Path

import pytest

from aeroforge.core.k3 import population, record, summarize
from aeroforge.verification.failsafe_verifier import verify


def test_accounting() -> None:
    cases = population()
    assert len(set(cases)) == len(cases) == 338
    rows = [
        dict(vehicle=v, seed=s, kind=k, action=a, verdict="PASS")
        for v, s, k, a in cases
    ]
    assert summarize(rows)["accepted"]
    rows[0]["verdict"] = "NOT_VERIFIED"
    assert not summarize(rows)["accepted"]
    with pytest.raises(ValueError):
        summarize(rows[1:] + [rows[-1]])


@pytest.mark.parametrize(
    ("vehicle", "kind", "action"),
    [
        ("quad_x_2kg", "ARM", "LINK"),
        ("quad_x_2kg", "LINK", "HOLD"),
        ("hexa_x_8kg", "GPS", "LAND"),
        ("quad_x_2kg", "NAV", "RTL"),
        ("hexa_x_8kg", "BAT", "WARN"),
    ],
)
def test_smoke_and_tamper(tmp_path: Path, vehicle: str, kind: str, action: str) -> None:
    record(tmp_path, (vehicle, 0, kind, action))
    assert verify(tmp_path) == {"verdict": "PASS"}
    if kind == "ARM":
        return
    path = tmp_path / "events.json"
    original = path.read_bytes()
    events = json.loads(original)
    action_event = next(e for e in events if e["id"] == "ACTION_" + action)
    stamp = action_event["t"]
    action_event["t"] += 0.5
    path.write_text(json.dumps(events))
    assert verify(tmp_path)["verdict"] == "FAIL"
    path.write_bytes(original)
    path = tmp_path / "truth.json"
    samples = json.loads(path.read_bytes())
    if action == "WARN":
        for s in samples:
            if s["e"] > 10:
                s["e"] = 10
    elif action == "HOLD":
        next(s for s in samples if s["t"] > stamp + 1)["e"] += 6
    else:
        next(s for s in samples if s["t"] == stamp)["target"] = [20, 0, -8]
    path.write_text(json.dumps(samples))
    assert verify(tmp_path)["verdict"] == "FAIL"
