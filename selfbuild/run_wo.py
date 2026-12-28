"""Run one self-build work order through AeroForge's own code agent, with feedback rounds.

Round 1 gives the AI the work order as written. If the sandboxed acceptance test or the AI reviewer fails, the next
round gives the same work order plus a "Feedback from the previous attempt" section (test output, reviewer findings,
the rejected patch). This is the information a human developer gets from CI. The lead never writes the solution.
From round 2 the AI thinks before it writes. If a round repeats the error of the round before, the next one starts without the rejected
patch, because the AI tends to copy it.

Usage (from the self-build repository root):
  python selfbuild/run_wo.py --wo selfbuild/K2/WO1a-rotor-geometry.md --test tests/selfbuild/test_wo1a_geometry.py \
      --python /path/to/python3.12 --data-dir DIR [--rounds 3]
Environment: AEROFORGE_OLLAMA_URL, AEROFORGE_BWRAP, AEROFORGE_SANDBOX_RO_PATHS as needed by the host.
"""

import argparse
import datetime as dt
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path


def _find_review(cas: Path, task_id: str) -> dict[str, object]:
    for path in cas.rglob("*"):
        if not path.is_file() or path.stat().st_size > 512_000:
            continue
        try:
            data = json.loads(path.read_bytes())
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(data, dict) and data.get("producer_task_id") == task_id:
            return data
    return {}


def _with_feedback(markdown: str, feedback: str) -> str:
    marker = "\n## Acceptance"
    head, sep, tail = markdown.partition(marker)
    section = f"\n## Feedback from the previous attempt (fix these problems)\n\n{feedback}\n"
    return head + section + sep + tail if sep else markdown + section


def _first_error(output: str) -> str:
    return next((line for line in output.splitlines() if re.match(r"E  |\w+Error\b|.*: error: ", line)), "")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wo", required=True, type=Path)
    parser.add_argument("--test", required=True, nargs="+")
    parser.add_argument("--lint", nargs="+", metavar="FILE")
    parser.add_argument("--tools-bin", type=Path, help="Defaults to toolsvenv/bin beside the data directory")
    parser.add_argument("--python", required=True)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--retry-profile", default="precise_qwen35_think", help="Producer profile from round 2")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()

    repo = args.repo.resolve()
    data = args.data_dir.resolve()
    data.mkdir(parents=True, exist_ok=True)
    original = (repo / args.wo).read_text()
    command = [args.python, "-I"]
    if args.lint or len(args.test) > 1:
        command.append("selfbuild/exam.py")
    command.extend(args.test)
    if args.lint:
        tools = args.tools_bin or data.parent / "toolsvenv" / "bin"
        command.extend(["--tools-bin", str(tools.resolve()), "--lint", *args.lint])
    test_cmd = shlex.join(command)
    feedback = error = ""
    for round_no in range(1, args.rounds + 1):
        requirement = data / f"{args.wo.stem}.round{round_no}.md"
        requirement.write_text(_with_feedback(original, feedback) if feedback else original)
        started = dt.datetime.now(dt.UTC).isoformat()
        proc = subprocess.run(
            [sys.executable, "-m", "aeroforge.code", "run", "--data-dir", str(data), "--repo", str(repo),
             "--requirement", str(requirement), "--test-cmd", test_cmd,
             *(["--producer-profile", args.retry_profile] if round_no > 1 else [])],
            capture_output=True, text=True, timeout=7200,
        )
        try:
            result = json.loads(proc.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            result = {"verdict": "ERROR", "tests_passed": False}
        review = _find_review(data / "cas", str(result.get("task_id", ""))) if result.get("task_id") else {}
        patch_sha = result.get("patch_sha256")
        patch = ""
        if isinstance(patch_sha, str):
            patch_path = data / "cas" / "sha256" / patch_sha[:2] / patch_sha[2:4] / patch_sha
            if patch_path.exists():
                patch = patch_path.read_text(errors="replace")
        record = {
            "wo": args.wo.stem, "round": round_no, "started": started, "verdict": result.get("verdict"),
            "tests_passed": result.get("tests_passed"), "reviewer": result.get("reviewer_verdict"),
            "model_calls": result.get("attempts"), "patch_sha256": patch_sha, "task_id": result.get("task_id"),
            "findings": review.get("findings", []), "stderr_tail": proc.stderr[-1500:],
        }
        with (data / "ledger.jsonl").open("a") as ledger:
            ledger.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(json.dumps({k: record[k] for k in ("wo", "round", "verdict", "tests_passed", "reviewer")}), flush=True)
        if result.get("verdict") == "PASS" and result.get("tests_passed"):
            accepted = data / "accepted"
            accepted.mkdir(exist_ok=True)
            (accepted / f"{args.wo.stem}.diff").write_text(patch)
            return 0
        findings = "\n".join(f"- {f}" for f in record["findings"]) or "- (no reviewer findings)"
        repeated = error != "" and error == _first_error(proc.stderr)
        error = _first_error(proc.stderr)
        feedback = (
            f"Round {round_no} was rejected.\n\nTest output:\n```\n{proc.stderr[-2500:].strip()}\n```\n\n"
            f"Reviewer findings:\n{findings}\n\n"
        ) + (
            "The round before failed with the same error. Start again from the requirement and work out the solution anew."
            if repeated else f"Rejected patch (do not repeat its mistakes):\n```diff\n{patch[:4000]}\n```"
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
