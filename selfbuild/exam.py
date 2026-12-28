"""Run every exam and lint check, preserving diagnostics even after a failure."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def run_exam(test: str, tools: Path | None, env: dict[str, str]) -> bool:
    """The plain script decides. Repeat a failure under pytest, if installed beside the linters, to show the compared values."""
    result = subprocess.run([sys.executable, "-I", test], env=env, capture_output=True, text=True)
    shown = result.stdout + result.stderr
    if result.returncode and tools and (tools / "python3").exists():
        detail = subprocess.run(
            [str(tools / "python3"), "-I", "-B", "-m", "pytest", "-q", "--no-header", "-rN", "-l", "--tb=short", "--noconftest",
             "-c", os.devnull, "--rootdir=.", "-p", "no:cacheprovider", test], env=env, capture_output=True, text=True,
        ).stdout
        if "\nE  " in detail:
            shown = detail
    print(shown, end="", flush=True)
    return not result.returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("tests", nargs="+")
    parser.add_argument("--tools-bin", type=Path)
    parser.add_argument("--lint", nargs="+")
    args = parser.parse_args()
    commands = []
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
    failed = not all([run_exam(test, args.tools_bin, env) for test in args.tests])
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
