"""Command line interface for the UAV task bank and planning experiments."""

import argparse
import json
from pathlib import Path

from aeroforge.application.uav_planning import plan_mission
from aeroforge.research.reporting import METRICS, compare, summarize
from aeroforge.research.runner import Planner, run
from aeroforge.research.taskbank import generate, write_bank


def _identifier(value: str) -> str:
    if not value or value in (".", "..") or Path(value).name != value:
        raise argparse.ArgumentTypeError("Expected a single experiment directory name")
    return value


def main(argv: list[str] | None = None, *, planner: Planner = plan_mission) -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    bank = commands.add_parser("taskbank")
    bank.add_argument("--split", required=True, choices=("dev", "holdout"))
    bank.add_argument("--seed", required=True, type=int)
    bank.add_argument("--per-family", required=True, type=int)
    bank.add_argument("--unsafe", required=True, type=int)
    bank.add_argument("--out", required=True, type=Path)

    experiment = commands.add_parser("run")
    experiment.add_argument("--tasks", required=True, type=Path)
    experiment.add_argument("--condition", required=True)
    experiment.add_argument("--repeats", required=True, type=int)
    experiment.add_argument("--profile", required=True)
    experiment.add_argument("--lessons", type=Path)
    experiment.add_argument("--limit", type=int)
    summary = commands.add_parser("summarize")
    comparison = commands.add_parser("compare")
    comparison.add_argument("--a", required=True, type=_identifier)
    comparison.add_argument("--b", required=True, type=_identifier)
    comparison.add_argument("--metric", choices=METRICS, default="pass_strict")
    for command in (experiment, summary):
        command.add_argument("--exp-id", required=True, type=_identifier)
    for command in (experiment, summary, comparison):
        command.add_argument("--root", required=True, type=Path)

    args = vars(parser.parse_args(argv))
    action = args.pop("command")
    try:
        if action == "taskbank":
            path = args.pop("out")
            write_bank(path, generate(**args))
        elif action == "run":
            run(**args, planner=planner)
        elif action == "summarize":
            summarize(**args)
        else:
            print(json.dumps(compare(**args)))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
