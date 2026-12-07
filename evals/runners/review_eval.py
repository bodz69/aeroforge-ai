"""Evaluate reviewer verdicts on seeded defects and clean patches."""

import argparse
import json
from dataclasses import dataclass
from difflib import unified_diff
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.role_profiles import RoleProfiles
from aeroforge.application.role_runner import RoleRunner
from aeroforge.application.tasks import TaskDefinition, TaskKind
from aeroforge.domain.model import ModelProfile
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.infrastructure.sandbox.worktree import Worktrees
from aeroforge.tool_gateway import build_tool_gateway

_CASES = Path(__file__).resolve().parents[1] / "dev" / "review_cases.jsonl"
_BASE = "def clamp(value, lower, upper):\n    return value\n"
_REQUIREMENT = {
    "acceptance_criteria": [
        "Clamp an integer to the inclusive interval [lower, upper], for lower <= upper.",
        "Preserve values inside the interval, including its endpoints.",
    ],
}


@dataclass(frozen=True)
class ReviewMetrics:
    defective: int
    clean: int
    false_pass: int
    false_fail: int


def _evidence(case):
    # The checked-in fixture supplies a replacement function body and test vectors.
    source = "def clamp(value, lower, upper):\n" + case["replacement"]
    patch = "".join(unified_diff(
        _BASE.splitlines(keepends=True), source.splitlines(keepends=True),
        fromfile="a/clamp.py", tofile="b/clamp.py",
    ))
    module = {}
    exec(compile(source, f"{case['id']}/clamp.py", "exec"), module)
    tests = []
    for vector in case["tests"]:
        actual = module["clamp"](*vector["args"])
        tests.append({"args": vector["args"], "expected": vector["expected"], "actual": actual})
    passed = all(test["actual"] == test["expected"] for test in tests)
    if passed == case["defective"]:
        raise ValueError(f"Deterministic tests disagree with the label for {case['id']}")
    return {"artifact": {"patch": patch}, "deterministic_tests": {"passed": passed, "checks": tests}}


def evaluate(profile: str, cases_path: Path = _CASES) -> ReviewMetrics:
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line]
    if profile == "fake":
        entry = ModelProfile(
            "fake", "fake", "review-fixture", "fixture-v1", "", "", "", 32768, "native", None, None,
        )
        registry = ModelRegistry({"fake": entry}, "review-fixture-v1")
        providers = {"fake": FakeProvider(
            json.dumps({"verdict": case["fake_verdict"], "findings": []}) for case in cases
        )}
    else:
        registry = ModelRegistry.load()
        if profile not in registry.entries:
            raise ValueError(f"Unknown model profile {profile!r}")
        providers = {"ollama": OllamaProvider()}

    defective = clean = false_pass = false_fail = 0
    next_attempt = count(1).__next__
    db = connect(":memory:")
    try:
        migrate(db)
        with TemporaryDirectory() as scratch:
            runner = RoleRunner(
                Gateway(registry, providers, SqliteModelTraces(db).write),
                build_tool_gateway(db, Worktrees(Path(scratch))),
                RoleProfiles.load(),
            )
            for case in cases:
                response = runner.run(
                    TaskDefinition(case["id"], "review-eval", case["id"], TaskKind.REVIEWER),
                    model_profile=profile, next_attempt=next_attempt,
                    requirement=_REQUIREMENT, evidence=_evidence(case),
                )
                approved = response.parsed["verdict"] == "APPROVE"
                if case["defective"]:
                    defective += 1
                    false_pass += approved
                else:
                    clean += 1
                    false_fail += not approved
    finally:
        db.close()
    return ReviewMetrics(defective, clean, false_pass, false_fail)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="Model registry profile, or fake for CI")
    parser.add_argument("--cases", type=Path, default=_CASES, help="JSONL case file (dev or holdout)")
    args = parser.parse_args()
    try:
        metrics = evaluate(args.profile, args.cases)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"False PASS: {metrics.false_pass}/{metrics.defective}")
    print(f"False FAIL: {metrics.false_fail}/{metrics.clean}")


if __name__ == "__main__":
    main()
