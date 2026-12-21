"""Run every exam and lint check, preserving diagnostics even after a failure."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("tests", nargs="+")
    parser.add_argument("--tools-bin", type=Path)
    parser.add_argument("--lint", nargs="+")
    args = parser.parse_args()
    commands = [[sys.executable, "-I", test] for test in args.tests]
    if args.lint:
        if not args.tools_bin:
            parser.error("--lint requires --tools-bin")
        commands.extend([
            [str(args.tools_bin / "ruff"), "check", *args.lint],
            [str(args.tools_bin / "mypy"), "--strict", *args.lint],
        ])

    # Keep caches out of the candidate worktree.
    # Bound allocator arenas and Ruff workers on many-core hosts under the sandbox address-space cap.
    env = dict(os.environ, MALLOC_ARENA_MAX="1", RAYON_NUM_THREADS="1",
               RUFF_NO_CACHE="true", MYPY_CACHE_DIR=os.devnull)
    failed = False
    for command in commands:
        try:
            if subprocess.run(command, env=env).returncode:
                failed = True
        except OSError as exc:
            print(exc, file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
