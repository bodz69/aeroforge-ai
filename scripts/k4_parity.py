"""Compare the common checks on an extracted copy of K2 campaign 01."""

import json
import sys
from pathlib import Path

from aeroforge.application.uav_admission import admit
from aeroforge.verification import uav_verifier as v1
from aeroforge.verification import uav_verifier_v2 as v2


def compare(root: Path) -> dict[str, object]:
    cases = {}
    for vehicle in ("quad_x_2kg", "hexa_x_8kg"):
        for seed in range(20):
            case = root / f"k2-{vehicle}-{seed:02}"
            contract, directory = case / "contract.json", case / "evidence"
            original = json.loads((case / "verification.json").read_bytes())
            one = v1._evaluate(directory, contract, v1.DEFAULT_POLICY, v1._Assessment())
            if original["verdict"] != one.verdict or one.verdict != "PASS":
                raise ValueError(case)
            rows = [
                [json.loads(line) for line in (directory / name).read_bytes().splitlines()]
                for name in ("telemetry.jsonl", "events.jsonl")
            ]
            two = v1._Assessment()
            v2.flight_checks(rows[0], rows[1], admit(json.loads(contract.read_bytes())).contract.inputs, two)
            checks = {c.name: c.ok for c in one.checks}
            shared = {c.name: [checks[c.name], c.ok] for c in two.checks}
            if len(shared) != 17 or not all(a == b for a, b in shared.values()):
                raise ValueError(case, shared)
            cases[case.name] = len(shared)
    return {
        "archive_sha256": "f2fb8f30e5522188005eecd2694e57efd6065239089fbb26bb2a004379c4f7ed",
        "matching_checks": cases,
        "total": sum(cases.values()),
    }


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2))
