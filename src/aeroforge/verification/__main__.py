"""Command-line access to the evidence verifier."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from aeroforge.verification.uav_verifier import DEFAULT_POLICY, verifier_sha256, verify


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    replay = commands.add_parser("replay")
    replay.add_argument("evidence_dir", type=Path)
    replay.add_argument("--contract", type=Path, required=True)
    replay.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    commands.add_parser("sha", help="print the verifier SHA-256 for the default policy")
    args = parser.parse_args()
    if args.command == "sha":
        print(verifier_sha256())
        return 0
    result = verify(args.evidence_dir, args.contract, args.policy)
    print(json.dumps(asdict(result)))
    return {"PASS": 0, "FAIL": 1, "NOT_VERIFIED": 2}[result.verdict]


if __name__ == "__main__":
    raise SystemExit(main())
