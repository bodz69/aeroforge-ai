import hashlib
import json
from dataclasses import replace

from aeroforge.skills import charge, diagnose, validation
from aeroforge.skills.__main__ import main


def test_charge_gate():
    report = validation.validate(charge.SKILL)
    assert report["passed"] and len(report["checks"]) == 7
    assert {check["name"] for check in report["checks"] if check["ok"]} == {
        "contracts", "determinism", "separation", "oracle", "sensitivity", "balance", "twin",
    }
    assert report["checks"][-1]["value"] == {"replays": 90, "failures": 0}


def test_cli_write_is_explicit(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(validation, "BANK", tmp_path)
    assert main(["validate", "charge"]) == 0
    assert json.loads(capsys.readouterr().out)["passed"]
    assert not list(tmp_path.iterdir())
    assert main(["validate", "diagnose", "--write"]) == 0
    report = json.loads((tmp_path / "diagnose/VALIDATION.json").read_bytes())
    assert report == json.loads(capsys.readouterr().out)


def test_freeze_rejects_insensitive_grader_and_hashes_valid_banks(tmp_path, monkeypatch):
    monkeypatch.setattr(validation, "BANK", tmp_path)
    broken = replace(diagnose.SKILL, grade=lambda *_: {"pass_strict": True})
    report = validation.freeze(broken)
    assert not report["passed"] and not list(tmp_path.iterdir())
    assert [c["name"] for c in report["checks"] if not c["ok"]] == ["sensitivity"]
    assert main(["freeze", "diagnose"]) == 0
    directory = tmp_path / "diagnose"
    manifest = json.loads((directory / "MANIFEST.json").read_bytes())
    assert manifest["seed"] == 20261216
    for name, count in (("dev_v1.jsonl", 40), ("holdout_v1.jsonl", 64)):
        data = (directory / name).read_bytes()
        assert manifest["sha256"][name] == hashlib.sha256(data).hexdigest()
        assert manifest["sizes"][name]["rows"] == len(data.splitlines()) == count


def test_separation_and_twin_checked_independently(monkeypatch):
    def generate(split, seed, per_family=None):
        rows = charge.generate(split, seed, per_family)
        if split == "holdout":
            rows[0]["input"]["uav"]["mass_kg"] = 6
        return rows

    monkeypatch.setattr(validation, "verify", lambda *_: {"verdict": "FAIL"})
    report = validation.validate(replace(charge.SKILL, generate=generate))
    failed = {c["name"] for c in report["checks"] if not c["ok"]}
    assert {"separation", "twin"} <= failed
