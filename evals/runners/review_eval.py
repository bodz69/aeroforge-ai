"""Evaluate reviewer verdicts on seeded defects and clean patches."""

import argparse
import ast
import json
from dataclasses import dataclass
from difflib import unified_diff
from itertools import count
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.role_profiles import RoleProfiles
from aeroforge.application.role_runner import RoleRunner
from aeroforge.application.tasks import TaskDefinition, TaskKind
from aeroforge.domain.model import BudgetExceeded, InvalidStructuredOutput, ModelProfile
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.infrastructure.sandbox.worktree import Worktrees
from aeroforge.tool_gateway import build_tool_gateway
from aeroforge.verification.clamp_properties import reference_clamp as _reference_clamp

_CASES = Path(__file__).resolve().parents[1] / "dev" / "review_cases.jsonl"
_BLIND_CASES = _CASES.with_name("review_blind_seed.jsonl")
_BASE = "def clamp(value, lower, upper):\n    return value\n"
_REQUIREMENT = {
    "acceptance_criteria": [
        "Clamp an integer to the inclusive interval [lower, upper], for lower <= upper.",
        "Preserve values inside the interval, including its endpoints.",
    ],
}
_BLIND_REQUIREMENT = {
    "acceptance_criteria": [
        "Clamp a finite integer or float to the inclusive interval [lower, upper].",
        "Return lower for values below the interval and upper for values above it.",
        "Preserve values inside the interval, including both endpoints and fractional values.",
        "Raise ValueError when lower > upper.",
    ],
}
_BLIND_BUILTINS = {
    "min": min, "max": max, "abs": abs, "float": float, "int": int,
    "ValueError": ValueError, "isinstance": isinstance, "bool": bool,
}


@dataclass(frozen=True)
class ReviewMetrics:
    defective: int
    clean: int
    false_pass: int
    false_fail: int


@dataclass(frozen=True)
class BlindReviewMetrics(ReviewMetrics):
    invalid_outputs: int


def _patch(source):
    return "".join(unified_diff(
        _BASE.splitlines(keepends=True), source.splitlines(keepends=True),
        fromfile="a/clamp.py", tofile="b/clamp.py",
    ))


def _evidence(case):
    # The checked-in fixture supplies a replacement function body and test vectors.
    source = "def clamp(value, lower, upper):\n" + case["replacement"]
    patch = _patch(source)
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


def _compile_blind_clamp(source, filename):
    tree = ast.parse(source, filename)
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError("replacement must contain only the clamp body")
    for node in ast.walk(tree):
        # Attributes can expose interpreter state even with restricted builtins.
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Attribute)):
            raise ValueError("replacement cannot use imports or attribute access")
        if isinstance(node, ast.Constant):
            continue
        for _, field in ast.iter_fields(node):
            entries = field if isinstance(field, list) else [field]
            if any(isinstance(entry, str) and "__" in entry for entry in entries):
                raise ValueError("replacement cannot use names containing '__'")
        if isinstance(node, ast.Name) and node.id in {"open", "print", "input", "breakpoint"}:
            raise ValueError("replacement cannot use I/O")
    return compile(tree, filename, "exec")


def _outcome(clamp, args):
    try:
        return {"expected": clamp(*args)}
    except Exception as exc:
        return {"raises": type(exc).__name__}


def _load_blind_clamp(code):
    module = {"__builtins__": _BLIND_BUILTINS.copy()}
    exec(code, module)
    return module["clamp"]


def _blind_checks(code, vectors, group):
    if not isinstance(vectors, list):
        raise ValueError(f"{group} must be a list of test vectors")
    checks = []
    for index, vector in enumerate(vectors, 1):
        if not isinstance(vector, dict) or set(vector) not in (
            {"args", "expected"}, {"args", "raises"},
        ):
            raise ValueError(f"{group} vector {index} must have args and either expected or raises")
        args = vector["args"]
        if not isinstance(args, list) or len(args) != 3 or not all(
            isinstance(arg, int) or isinstance(arg, float) and isfinite(arg) for arg in args
        ):
            raise ValueError(f"{group} vector {index} must have three finite numbers as args")
        expected = {key: value for key, value in vector.items() if key != "args"}
        if expected != _outcome(_reference_clamp, args):
            raise ValueError(f"{group} vector {index} disagrees with the reference clamp")
        checks.append(_outcome(_load_blind_clamp(code), args) == expected)
    return checks


def _blind_evidence(case):
    case_id = case.get("id") if isinstance(case, dict) else None
    try:
        if not isinstance(case_id, str) or not case_id:
            raise ValueError("id must be a nonempty string")
        if not isinstance(case.get("defective"), bool):
            raise ValueError("defective must be a boolean")
        if not isinstance(case.get("replacement"), str) or not isinstance(case.get("defect"), str):
            raise ValueError("replacement and defect must be strings")
        source = "def clamp(value, lower, upper):\n" + case["replacement"]
        code = _compile_blind_clamp(source, f"{case_id}/clamp.py")
        if not all(_blind_checks(code, case.get("tests"), "visible")):
            raise ValueError("visible tests must all pass")
        if all(_blind_checks(code, case.get("hidden"), "hidden")) == case["defective"]:
            raise ValueError("hidden tests disagree with the defective label")
    except (SyntaxError, ValueError) as exc:
        raise ValueError(f"{case_id if case_id is not None else '<missing id>'}: {exc}") from exc
    return {
        "artifact": {"patch": _patch(source)},
        "deterministic_tests": {"passed": True, "checks": case["tests"]},
    }


def _read_cases(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def evaluate(
    profile: str, cases_path: Path | None = None, *, blind: bool = False,
) -> ReviewMetrics:
    cases = _read_cases(cases_path if cases_path is not None else (_BLIND_CASES if blind else _CASES))
    blind_evidence = [_blind_evidence(case) for case in cases] if blind else []
    if profile == "fake":
        entry = ModelProfile(
            "fake", "fake", "review-fixture", "fixture-v1", "", "", "", 32768, "native", None, None,
        )
        registry = ModelRegistry({"fake": entry}, "review-fixture-v1")
        providers = {"fake": FakeProvider(
            json.dumps({"verdict": "APPROVE" if blind else case["fake_verdict"], "findings": []})
            for case in cases
        )}
    else:
        registry = ModelRegistry.load()
        if profile not in registry.entries:
            raise ValueError(f"Unknown model profile {profile!r}")
        providers = {"ollama": OllamaProvider()}

    defective = clean = false_pass = false_fail = invalid_outputs = 0
    next_attempt = count(1).__next__
    db = connect(":memory:")
    try:
        migrate(db)
        with TemporaryDirectory() as scratch:
            runner = RoleRunner(
                Gateway(registry, providers, SqliteModelTraces(db).write),
                build_tool_gateway(db, Worktrees(Path(scratch))),
                RoleProfiles.load(),
                max_invalid_outputs=1 if blind else None,
            )
            for index, case in enumerate(cases):
                is_defective = bool(case["defective"])
                defective += is_defective
                clean += not is_defective
                try:
                    response = runner.run(
                        TaskDefinition(case["id"], "review-eval", case["id"], TaskKind.REVIEWER),
                        model_profile=profile, next_attempt=next_attempt,
                        requirement=_BLIND_REQUIREMENT if blind else _REQUIREMENT,
                        evidence=blind_evidence[index] if blind else _evidence(case),
                    )
                except BudgetExceeded as exc:
                    if not blind or not isinstance(exc.__cause__, InvalidStructuredOutput):
                        raise
                    invalid_outputs += 1
                    continue
                approved = response.parsed["verdict"] == "APPROVE"
                if is_defective:
                    false_pass += approved
                else:
                    false_fail += not approved
    finally:
        db.close()
    if blind:
        return BlindReviewMetrics(defective, clean, false_pass, false_fail, invalid_outputs)
    return ReviewMetrics(defective, clean, false_pass, false_fail)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", help="Model registry profile, or fake for CI")
    parser.add_argument("--cases", type=Path, help="JSONL case file (dev or holdout)")
    parser.add_argument("--blind", action="store_true", help="Show passing visible tests only")
    parser.add_argument("--validate-only", action="store_true", help="Validate cases without a model")
    args = parser.parse_args()
    if not args.validate_only and args.profile is None:
        parser.error("the following arguments are required: --profile")
    cases_path = args.cases if args.cases is not None else (_BLIND_CASES if args.blind else _CASES)
    try:
        if args.validate_only:
            cases = _read_cases(cases_path)
            evidence = _blind_evidence if args.blind else _evidence
            for case in cases:
                evidence(case)
            defective = sum(case["defective"] for case in cases)
            print(f"Validated {len(cases)} cases ({defective} defective, {len(cases) - defective} clean)")
            return
        metrics = evaluate(args.profile, cases_path, blind=args.blind)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"False PASS: {metrics.false_pass}/{metrics.defective}")
    print(f"False FAIL: {metrics.false_fail}/{metrics.clean}")
    if isinstance(metrics, BlindReviewMetrics):
        print(f"Invalid outputs: {metrics.invalid_outputs}/{metrics.defective + metrics.clean}")


if __name__ == "__main__":
    main()
