import hashlib
import json
import shutil
from pathlib import Path

import pytest

from aeroforge.domain.uav import canonical_contract_json

SMOKE_001 = Path(__file__).parent / "fixtures/uav/smoke-001"
GOLDEN = SMOKE_001.with_name("smoke-002")


class UavEvidence:
    def __init__(self, directory):
        self.directory = directory
        self.contract_path = directory / "contract.json"
        self.manifest_path = directory / "manifest.json"

    def read(self, name):
        return json.loads((self.directory / name).read_bytes())

    def rows(self, name):
        return [json.loads(line) for line in (self.directory / name).read_bytes().splitlines()]

    def write_json(self, name, data):
        (self.directory / name).write_text(json.dumps(data) + "\n", encoding="utf-8")

    def write_rows(self, name, rows):
        (self.directory / name).write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8",
        )

    def refresh_integrity(self):
        manifest = self.read("manifest.json")
        for artifact in manifest["artifacts"]:
            raw = (self.directory / artifact["name"]).read_bytes()
            artifact.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
        self.write_json("manifest.json", manifest)

    def bind_contract(self, contract):
        """Rebind the copied flight records to a deliberately altered test contract."""
        self.write_json("contract.json", contract)
        manifest = self.read("manifest.json")
        contract_hash = hashlib.sha256(canonical_contract_json(contract)).hexdigest()
        identity = {"run_id": manifest["run_id"], "experiment_contract_sha256": contract_hash}
        telemetry = self.rows("telemetry.jsonl")
        events = self.rows("events.jsonl")
        ground = self.read("ground_truth.json")
        for row in [*telemetry, *events, ground]:
            row.update(identity)
        self.write_rows("telemetry.jsonl", telemetry)
        self.write_rows("events.jsonl", events)
        self.write_json("ground_truth.json", ground)
        manifest.update(
            **identity, policy_sha256=contract["policy_ref"]["sha256"], verifier_sha256=contract["verifier_ref"]["sha256"],
        )
        self.write_json("manifest.json", manifest)
        self.refresh_integrity()


@pytest.fixture
def smoke_001(tmp_path):
    return UavEvidence(shutil.copytree(SMOKE_001, tmp_path / SMOKE_001.name))


@pytest.fixture
def uav_evidence(tmp_path):
    if not GOLDEN.exists():
        pytest.skip("awaiting re-flown golden smoke-002")
    return UavEvidence(shutil.copytree(GOLDEN, tmp_path / GOLDEN.name))
