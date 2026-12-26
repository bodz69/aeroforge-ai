"""Command line interface for the UAV skill banks and experiments."""

import argparse
import json
from pathlib import Path

from aeroforge.research.reporting import METRICS, compare, summarize
from aeroforge.research.runner import Planner, run
from aeroforge.research.taskbank import generate, write_bank
from aeroforge.skills import plan
from aeroforge.skills.registry import ANSWER_FORMATS, get, research_eligible


def _identifier(value: str) -> str:
    if not value or value in (".", "..") or Path(value).name != value:
        raise argparse.ArgumentTypeError("Expected a single experiment directory name")
    return value


def main(argv: list[str] | None = None, *, planner: Planner = plan.planner) -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    bank = commands.add_parser("taskbank")
    bank.add_argument("--split", required=True, choices=("train", "dev", "holdout"))
    bank.add_argument("--seed", required=True, type=int)
    bank.add_argument("--per-family", type=int)
    bank.add_argument("--unsafe", type=int)
    bank.add_argument("--out", required=True, type=Path)

    experiment = commands.add_parser("run")
    for command in (bank, experiment):
        command.add_argument("--skill", choices=tuple(research_eligible()), default="plan")
    experiment.add_argument("--tasks", required=True, type=Path)
    experiment.add_argument("--condition", required=True)
    experiment.add_argument("--repeats", required=True, type=int)
    experiment.add_argument("--profile", required=True)
    experiment.add_argument("--lessons", type=Path)
    experiment.add_argument("--limit", type=int)
    experiment.add_argument("--answer-format", choices=ANSWER_FORMATS, default="v1")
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
            skill = get(args.pop("skill"))
            unsafe = args.pop("unsafe")
            if skill.name == "plan" and args["split"] != "train":
                if unsafe is None or args["per_family"] is None:
                    parser.error("plan requires --per-family and --unsafe")
                rows = generate(**args, unsafe=unsafe)
            else:
                if unsafe is not None:
                    parser.error("--unsafe applies only to the original plan dev and holdout banks")
                rows = skill.generate(**args)
            write_bank(path, rows)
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
