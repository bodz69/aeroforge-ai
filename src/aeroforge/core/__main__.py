"""Command-line interface for AFP."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from . import params, vehicle


def _object(path: Path) -> params.Row:
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = (
        parser.add_subparsers(required=True)
        .add_parser("params")
        .add_subparsers(dest="command", required=True)
    )
    listing = commands.add_parser("list")
    listing.add_argument(
        "--group",
        choices=sorted({name.split("_")[0] for name in params.default_params()}),
    )
    checking = commands.add_parser("check")
    for option in ("vehicle", "site", "params"):
        checking.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "list":
        rows = [
            params.meta(name)
            for name in params.default_params()
            if not args.group or name.startswith(args.group + "_")
        ]
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    try:
        issues = params.check(
            _object(args.params), vehicle.load(args.vehicle), _object(args.site)
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps([asdict(issue) for issue in issues], ensure_ascii=False, indent=2))
    return int(any(issue.severity == "error" for issue in issues))


if __name__ == "__main__":
    raise SystemExit(main())
