"""M2: Replay accepted a run without its finalization marker."""

import json
import subprocess
import sys

import pytest


@pytest.mark.parametrize("status", [None, "DRAFT"])
def test_replay_requires_finalized_manifest(uav_evidence, status):
    manifest = uav_evidence.read("manifest.json")
    if status is None:
        del manifest["status"]
    else:
        manifest["status"] = status
    uav_evidence.write_json("manifest.json", manifest)

    replay = subprocess.run(
        [
            sys.executable, "-m", "aeroforge.verification", "replay", uav_evidence.directory,
            "--contract", uav_evidence.contract_path,
        ],
        capture_output=True, text=True, check=False,
    )
    assert replay.returncode == 2, replay.stderr
    result = json.loads(replay.stdout)
    assert result["verdict"] == "NOT_VERIFIED"
    assert result == json.loads((uav_evidence.directory.parent / "verification.json").read_bytes())
    assert not (uav_evidence.directory / "verification.json").exists()
