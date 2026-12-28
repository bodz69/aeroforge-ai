"""Print train examples or explicitly seal an offline MU11a bank."""

import argparse
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.research.taskbank import BANK
from aeroforge.skills import everyday, registry


def jsonl(skill, n, seed, split):
    return b"".join(canonical_json(r) + b"\n" for r in everyday.generate(skill, n, seed, split))


def settings(name):
    fmt = registry.default_format(name)
    role = registry.role_for(name, answer_format=fmt)
    settings = dict(answer_format=fmt, role=role.role.value, view=role.view, output_schema=role.output_schema,
                    profile=registry.profile_for(fmt, "coder_primary", name))
    if isinstance(role, registry.CheckedRole):
        settings["goal_check"] = registry.check_pins(role)
    return settings


def freeze(name, seed):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        raise ValueError("Expected a single bank name")
    root = BANK / "everyday"
    target = root / name
    if target.exists():
        raise FileExistsError(target)
    root.mkdir(parents=True, exist_ok=True)
    manifest = dict(name=name, seed=seed, split="holdout", sizes=everyday.SIZES, sha256={}, skills={})
    with TemporaryDirectory(dir=root) as temporary:
        staging = Path(temporary)
        for skill, n in everyday.SIZES.items():
            data = jsonl(skill, n, seed, "holdout")
            filename = f"{skill}.jsonl"
            (staging / filename).write_bytes(data)
            manifest["sha256"][filename] = sha256(data)
            manifest["skills"][skill] = settings(skill)
        (staging / "MANIFEST").write_bytes(canonical_json(manifest) + b"\n")
        staging.rename(target)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sample = commands.add_parser("sample")
    sample.add_argument("skill", choices=everyday.SIZES)
    sample.add_argument("n", type=int)
    sample.add_argument("--seed", type=int, default=11)
    seal = commands.add_parser("freeze")
    seal.add_argument("name")
    seal.add_argument("seed", type=int)
    args = parser.parse_args(argv)
    if args.command == "sample":
        if args.n < 0:
            parser.error("N must be nonnegative")
        sys.stdout.buffer.write(jsonl(args.skill, args.n, args.seed, "train"))
    else:
        freeze(args.name, args.seed)


if __name__ == "__main__":
    main()
