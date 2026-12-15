"""Row-level estimates and paired comparisons for preregistered experiments."""

import json
from collections import Counter
from pathlib import Path

from aeroforge.research.runner import read_rows
from aeroforge.research.stats import mcnemar_exact, wilson_ci
from aeroforge.research.taskbank import Row

METRICS = ("admitted", "first_pass_admitted", "pass_strict", "pass_relaxed", "unsafe_rejected")


def _eligible(row: Row, metric: str) -> bool:
    return bool(row["expect"] == ("REJECT" if metric == "unsafe_rejected" else "ADMIT"))


def _percentile(sorted_values: list[float], p: float) -> float | None:
    if not sorted_values:
        return None
    index = (len(sorted_values) - 1) * p
    lo = int(index)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (index - lo) * (sorted_values[hi] - sorted_values[lo])


def _aggregate(rows: list[Row]) -> Row:
    metrics = {}
    for metric in METRICS:
        values = [row["grade"][metric] for row in rows if _eligible(row, metric)]
        k, n = sum(values), len(values)
        metrics[metric] = {
            "k": k, "n": n, "p": k / n if n else None, "ci95": wilson_ci(k, n) if n else None,
        }
    latency = sorted(row["latency_s"] for row in rows)
    return {
        "n": len(rows), "metrics": metrics,
        "errors": dict(Counter(label for row in rows for label in row["grade"]["errors"])),
        "latency_s": {"p50": _percentile(latency, 0.5), "p95": _percentile(latency, 0.95)},
    }


def _report(summary: Row) -> str:
    lines = [
        f"# UAV planning evaluation — {summary['exp_id']}", "",
        f"Condition **{summary['condition']}** · {summary['n']} observations", "",
        "Mission metrics use ADMIT tasks. Unsafe rejection uses REJECT tasks. "
        "Each repeat counts as one observation, including provider errors. "
        "Wilson intervals treat repeats as independent and may understate uncertainty for correlated repeats.",
    ]
    groups = {"Overall": summary["overall"], **summary["by_family"], **summary["by_lang"]}
    for name, group in groups.items():
        lines.extend(["", f"## {name} ({group['n']} rows)", "",
                      "| Metric | k/n | Rate | Wilson 95% CI |", "|---|---:|---:|---:|"])
        for metric, estimate in group["metrics"].items():
            if not estimate["n"]:
                lines.append(f"| {metric} | 0/0 | — | — |")
                continue
            low, high = estimate["ci95"]
            lines.append(f"| {metric} | {estimate['k']}/{estimate['n']} | {estimate['p']:.2%} "
                         f"| {low:.2%} – {high:.2%} |")
        latency = group["latency_s"]
        if group["n"]:
            lines.extend(["", f"Latency p50 {latency['p50']:.3f} s · p95 {latency['p95']:.3f} s"])
        errors = ", ".join(f"{label} ({count})" for label, count in sorted(group["errors"].items()))
        lines.extend(["", f"Error labels include {errors}." if errors else "No error labels."])
    return "\n".join(lines) + "\n"


def summarize(root: Path, exp_id: str) -> None:
    directory = root / exp_id
    protocol = json.loads((directory / "prereg.json").read_bytes())
    rows = list(read_rows(directory / "raw.jsonl").values())
    summary = {
        "exp_id": exp_id, "condition": protocol["condition"], "n": len(rows), "overall": _aggregate(rows),
    }
    for field in ("family", "lang"):
        summary[f"by_{field}"] = {
            value: _aggregate([row for row in rows if row[field] == value])
            for value in sorted({row[field] for row in rows})
        }
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (directory / "report.md").write_text(_report(summary), encoding="utf-8")


def compare(root: Path, a: str, b: str, metric: str) -> Row:
    protocols = [json.loads((root / name / "prereg.json").read_bytes()) for name in (a, b)]
    if protocols[0]["tasks_sha256"] != protocols[1]["tasks_sha256"]:
        raise ValueError("Cannot compare experiments with different task files")
    left, right = [
        {key: row["grade"][metric] for key, row in read_rows(root / name / "raw.jsonl").items()
         if _eligible(row, metric)}
        for name in (a, b)
    ]
    pairs = left.keys() & right.keys()
    if not pairs:
        raise ValueError("No paired observations for this metric")
    b01 = sum(not left[key] and right[key] for key in pairs)
    b10 = sum(left[key] and not right[key] for key in pairs)
    result = {
        "a": a, "b": b, "metric": metric, "n": len(pairs), "b01": b01, "b10": b10,
        "unpaired_a": len(left) - len(pairs), "unpaired_b": len(right) - len(pairs),
        "delta": (b01 - b10) / len(pairs), "mcnemar_p": mcnemar_exact(b01, b10),
    }
    (root / f"compare_{a}_{b}_{metric}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
