"""A single process owns one fenced simulation and its evidence directory."""

import argparse
import json
import signal
from pathlib import Path

from aeroforge.application.core_admission_v3 import admit, POLICY, runner_sha256
from aeroforge.core_runner.offline import restrict_network
from aeroforge.core_runner_v3.recording import Recorder
from aeroforge.domain.core_release import check_release


def main() -> int:
    parser = argparse.ArgumentParser()
    run = parser.add_subparsers(required=True).add_parser("run")
    run.add_argument("--contract", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--run-id", required=True)
    run.add_argument("--token", type=int, required=True)
    run.add_argument("--limit-s", type=int)
    args = parser.parse_args()
    restrict_network()
    exp = admit(json.loads(args.contract.read_bytes()), run_id=args.run_id)
    limit = args.limit_s if args.limit_s is not None else exp.max_duration_s
    if args.token < 1 or not 0 < limit <= exp.max_duration_s:
        parser.error("Invalid token or simulated deadline")
    sim = exp.data["simulator"]
    check_release(sim["release_id"], sim["release_sha256"])
    if runner_sha256() != json.loads(POLICY.read_bytes())["runner_sha256"]:
        raise ValueError("Unpinned MU7 runner")
    stopped = False

    def cancel(*_: object) -> None:
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGTERM, cancel)
    signal.signal(signal.SIGINT, cancel)
    with Recorder(args.out, exp, args.token) as log:
        try:
            if stopped or (log.out / "CANCEL").exists():
                raise InterruptedError("Cancelled before launch")
            from aeroforge.core_runner_v3.flight import fly

            fly(exp, log, limit, lambda: stopped or (log.out / "CANCEL").exists())
        except InterruptedError as exc:
            log.lifecycle = "CANCELLED"
            log.event("run", "error", detail=str(exc))
        except Exception as exc:
            log.event("run", "error", detail=str(exc))
        else:
            log.lifecycle = "COMPLETED"
    print(json.dumps(dict(lifecycle=log.lifecycle, run_id=args.run_id)))
    return 0 if log.lifecycle == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
