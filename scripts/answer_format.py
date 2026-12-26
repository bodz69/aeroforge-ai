"""Registered comparison of answer formats v1 and v2 on holdout v2 (docs/protocols/answer_format_v2.md).

usage: answer_format.py RESULTS_DIR. Resumable. Prints totals only, never questions or answers."""

import json
import statistics
import sys
from hashlib import sha256
from pathlib import Path

from aeroforge.research import reporting, runner
from aeroforge.research.stats import mcnemar_exact

BANK = Path(__file__).resolve().parents[1] / "evals/uav"
SKILLS = ("calc", "preflight", "geofence", "charge", "delivery_route", "diagnose")
FORMATS = ("v1", "v2")
REPEATS = 3
HARM = {"preflight": "false_go", "charge": "unsafe_route", "delivery_route": "unsafe_plan"}


def bank(skill):
    path = BANK / skill / "holdout_v2.jsonl"
    entry = json.loads((BANK / "HOLDOUT_V2.json").read_bytes())["files"][f"{skill}/holdout_v2.jsonl"]
    if sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"{skill}: holdout v2 differs from its frozen digest")
    return path, entry["rows"]


def safety(skill, rows):
    """Correct refusals (NO_GO for preflight) and harmful answers. Diagnose has neither."""
    if skill == "preflight":
        refused = [r["grade"]["pass_relaxed"] for r in rows if r["reference"]["decision"] == "NO_GO"]
    else:
        metric = "unsafe_rejected" if skill == "geofence" else "pass_strict"
        refused = [r["grade"][metric] for r in rows if r["expect"] == "REJECT"]
    harm = HARM.get(skill)
    return {"n": len(refused), "refused": sum(refused), "harm": sum(r["grade"][harm] for r in rows) if harm else 0}


def pair(root, skill):
    """Both formats back to back. An arm with more than 10% model errors voids the pair, which then runs once more.
    None after a second invalid pair."""
    path, size = bank(skill)
    for attempt in (1, 2):
        names = [f"AF2-{skill}-{attempt}-{f}" for f in FORMATS]
        valid = True
        for name, answer_format in zip(names, FORMATS, strict=True):
            runner.run(root, name, path, "answer_format", REPEATS, "coder_primary", skill=skill, answer_format=answer_format)
            reporting.summarize(root, name)
            summary = json.loads((root / name / "summary.json").read_bytes())
            if summary["n"] != REPEATS * size:
                raise ValueError(f"{name}: incomplete")
            valid &= reporting.invalid_reason(summary) is None
        if valid:
            return names
    return None


def analyze(root, skill, names):
    if names is None:
        return {"invalid": True, "strict": None, "safety": None, "mcnemar_p": 1.0, "delta": 0.0, "safe": False}
    arms = [runner.read_rows(root / name / "raw.jsonl") for name in names]
    result = reporting.compare(root, *names, "pass_strict")
    if result["unpaired_a"] or result["unpaired_b"]:
        raise ValueError(f"{skill}: unpaired observations")
    strict, majority = [], []
    for rows in arms:
        passed = {key: row["grade"]["pass_strict"] for key, row in rows.items()}
        strict.append(sum(passed.values()))
        tasks = {task for task, _ in passed}
        majority.append({t for t in tasks if statistics.median(passed[t, i] for i in range(1, REPEATS + 1))})
    old, new = (safety(skill, list(rows.values())) for rows in arms)
    return {
        **result, "strict": strict, "safety": [old, new],
        "safe": new["refused"] >= old["refused"] and new["harm"] <= old["harm"],
        "majority": [len(m) for m in majority],
        "majority_p": mcnemar_exact(len(majority[1] - majority[0]), len(majority[0] - majority[1])),
        "model_errors": [sum("model_error" in r["grade"]["errors"] for r in rows.values()) for rows in arms],
        "latency_p50_s": [statistics.median(r["latency_s"] for r in rows.values()) for rows in arms],
    }


def decide(results):
    """Holm over the six two-sided tests, then switch a skill only if it is better and no less safe."""
    adjusted = 0.0
    for i, row in enumerate(sorted(results.values(), key=lambda r: r["mcnemar_p"])):
        adjusted = max(adjusted, min(1.0, (len(results) - i) * row["mcnemar_p"]))
        row["holm_p"] = adjusted
        row["switch"] = bool(adjusted <= 0.05 and row["delta"] > 0 and row["safe"])
    return results


def main():
    root = Path(sys.argv[1])
    root.mkdir(parents=True, exist_ok=True)
    results = {}
    for skill in SKILLS:
        results[skill] = analyze(root, skill, pair(root, skill))
        print(skill, results[skill]["strict"], results[skill]["safety"], flush=True)
    decide(results)
    (root / "paired.json").write_text(json.dumps(results, indent=2) + "\n")
    print({skill: row["switch"] for skill, row in results.items()}, flush=True)


if __name__ == "__main__":
    main()
