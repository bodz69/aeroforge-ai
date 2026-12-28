"""Candidate-only sim6 exam. The lead runs this before making a core release."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def test_interrupted_leg():
    from aeroforge.application.core_admission_v3 import admit
    from aeroforge.core_runner_v3.flight import fly
    from aeroforge.core_runner_v3.recording import Recorder
    from aeroforge.domain.uav import canonical_contract_json
    from aeroforge.verification.uav_verifier_v3 import verify
    from scripts.k4_incidents import population

    failed = {}
    for case in population(1):
        if case["incident"]["kind"] not in ("LINK_LOSS", "GPS_GLITCH"):
            continue
        with TemporaryDirectory() as folder:
            root = Path(folder)
            contract = root / "contract.json"
            contract.write_bytes(canonical_contract_json(case))
            exp = admit(case)
            # Exercise the candidate in process. No installed release or external flight.
            with Recorder(root / "flight", exp, 1) as log:
                fly(exp, log, exp.max_duration_s, lambda: False)
                assert log.incident["kind"] == case["incident"]["kind"]
                log.lifecycle = "COMPLETED"
            result = verify(root / "flight", contract)
            if result.verdict != "PASS":
                failed[case["experiment_id"]] = [
                    (c.name, c.detail) for c in result.checks if not c.ok
                ]
    assert not failed, failed


if __name__ == "__main__":
    test_interrupted_leg()
