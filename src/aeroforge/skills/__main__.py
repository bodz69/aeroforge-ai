"""Validate or freeze a UAV skill bank."""

import argparse
import json

from aeroforge.skills.validation import freeze, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aeroforge.skills")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate")
    check.add_argument("name")
    check.add_argument("--write", action="store_true")
    commands.add_parser("freeze").add_argument("name")
    args = parser.parse_args(argv)
    try:
        report = validate(args.name, write=args.write) if args.command == "validate" else freeze(args.name)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
