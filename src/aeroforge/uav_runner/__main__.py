"""Command-line entry point for a standalone SITL run."""

import argparse
import asyncio
import json
import signal
import sys
from pathlib import Path
from threading import Event
from types import FrameType

from aeroforge.application.uav_admission import admit
from aeroforge.domain.uav import SimulatorBusy
from aeroforge.uav_runner.runner import run_experiment


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True, dest="command")
    run = commands.add_parser("run")
    run.add_argument("--contract", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--run-id", required=True)
    run.add_argument("--token", required=True, type=int)
    args = parser.parse_args()
    cancelled = Event()

    def request_cancel(signum: int, frame: FrameType | None) -> None:
        cancelled.set()

    signal.signal(signal.SIGINT, request_cancel)
    signal.signal(signal.SIGTERM, request_cancel)
    try:
        experiment = admit(json.loads(args.contract.read_bytes()), run_id=args.run_id)
        manifest = asyncio.run(run_experiment(
            experiment, args.out, args.run_id, args.token, cancelled=cancelled.is_set,
        ))
    except SimulatorBusy as exc:
        print(str(exc), file=sys.stderr)
        return 75
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0 if manifest["lifecycle"] == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
