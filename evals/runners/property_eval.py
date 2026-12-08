"""Measure the clamp property suite against the blind review fixtures."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from aeroforge.verification.clamp_properties import clamp_suite
from aeroforge.verification.properties import DEFAULT_EXAMPLES, DEFAULT_SEED

if __package__:
    from .review_eval import _compile_blind_clamp, _load_blind_clamp, _read_cases
else:
    from review_eval import _compile_blind_clamp, _load_blind_clamp, _read_cases


@dataclass(frozen=True)
class PropertyMetrics:
    defective: int
    clean: int
    caught: int
    false_fail: int
    escaped: tuple[str, ...]
    runtime_s: float


def evaluate(
    cases_path: Path, *, seed: int = DEFAULT_SEED, examples: int = DEFAULT_EXAMPLES,
) -> PropertyMetrics:
    start = perf_counter()
    defective = clean = caught = false_fail = 0
    escaped = []
    for case in _read_cases(cases_path):
        case_id = case["id"]
        source = "def clamp(value, lower, upper):\n" + case["replacement"]
        code = _compile_blind_clamp(source, f"{case_id}/clamp.py")

        def clamp(value, lower, upper):
            return _load_blind_clamp(code)(value, lower, upper)

        results = [prop.run(seed=seed, examples=examples) for prop in clamp_suite(clamp)]
        failed = any(not result.passed for result in results)
        if case["defective"]:
            defective += 1
            caught += failed
            if not failed:
                escaped.append(case_id)
        else:
            clean += 1
            false_fail += failed
    return PropertyMetrics(defective, clean, caught, false_fail, tuple(escaped), perf_counter() - start)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True, help="Blind JSONL case file")
    args = parser.parse_args()
    metrics = evaluate(args.cases)
    print(f"Defects caught: {metrics.caught}/{metrics.defective}")
    print(f"Clean falsely failed: {metrics.false_fail}/{metrics.clean}")
    print(f"Escaped defect IDs: {', '.join(metrics.escaped) or 'none'}")
    print(f"Runtime: {metrics.runtime_s:.3f}s (seed={DEFAULT_SEED}, {DEFAULT_EXAMPLES} examples per property)")


if __name__ == "__main__":
    main()
