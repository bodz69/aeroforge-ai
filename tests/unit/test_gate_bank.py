import json
from hashlib import sha256

import pytest

from aeroforge.skills.registry import V3_SKILLS, get
from scripts import gate_bank


def test_frozen_mu2b_manifest():
    folder = gate_bank.BANK / "gate" / "mu2b"
    manifest = json.loads((folder / "MANIFEST.json").read_bytes())
    assert manifest["first_seed"] == 20261228 and manifest["per_family"] == 8
    sizes = {f"{s}.jsonl": 8 * len(get(s).families) + (8 if s == "plan" else 0) for s in V3_SKILLS}
    sizes.update({f"{s}_unsafe.jsonl": 16 for s in ("geofence", "charge", "delivery_route")})
    assert sizes == {name: entry["rows"] for name, entry in manifest["files"].items()}
    for name, entry in manifest["files"].items():
        assert sha256((folder / name).read_bytes()).hexdigest() == entry["sha256"]
    with pytest.raises(FileExistsError):
        gate_bank.freeze("mu2b", 1)


def test_unsafe_draw_skips_old_and_main_tasks(monkeypatch):
    def generate(split, seed, size):
        return [{"split": split, "family": "unsafe", "input": [seed, i]} for i in range(size)]

    monkeypatch.setattr(gate_bank, "get", lambda name: type("Skill", (), {"generate": generate}))
    excluded = {"[1, 3]", "[2, 0]"}
    seed, rows = gate_bank.fresh("charge", 1, excluded, extra=True)
    assert seed == 3 and len(rows) == 16
    assert gate_bank.fresh("charge", 1, excluded, extra=True)[0] == 4
