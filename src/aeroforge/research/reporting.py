"""Row-level estimates and paired comparisons for preregistered experiments."""

import json
from collections import Counter
from pathlib import Path

from aeroforge.research.runner import read_rows
from aeroforge.research.stats import mcnemar_exact, wilson_ci
from aeroforge.research.taskbank import Row
from aeroforge.skills.registry import get

_PASS = ("pass_strict", "pass_relaxed")
_PLAN = ("admitted", "first_pass_admitted", *_PASS, "unsafe_rejected")
METRICS = (*_PLAN, "false_go")


def invalid_reason(summary: Row) -> str | None:
    n = summary.get("n")
    errors = summary.get("overall", {}).get("errors", {}).get("model_error", 0)
    if n is not None and errors > 0.10 * n:
        return f"{errors}/{n} lỗi model (AI không phản hồi)"
    return None


def _metrics(skill: str) -> tuple[str, ...]:
    if skill == "plan":
        return _PLAN
    safety = get(skill).safety_metric
    return (*_PASS, safety) if safety else _PASS


def _eligible(row: Row, metric: str) -> bool:
    if row.get("skill", "plan") == "plan":
        return bool(row["expect"] == "REJECT") == (metric == "unsafe_rejected")
    if metric == "unsafe_rejected":
        return bool(row["expect"] == "REJECT")
    if metric == "false_go":
        return bool(row["reference"]["decision"] == "NO_GO")
    return True


def _percentile(sorted_values: list[float], p: float) -> float | None:
    if not sorted_values:
        return None
    index = (len(sorted_values) - 1) * p
    lo = int(index)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (index - lo) * (sorted_values[hi] - sorted_values[lo])


def _scores(rows: list[Row], skill: str, grade: str) -> Row:
    metrics = {}
    for metric in _metrics(skill):
        values = [row[grade][metric] for row in rows if _eligible(row, metric)]
        k, n = sum(values), len(values)
        metrics[metric] = {
            "k": k, "n": n, "p": k / n if n else None, "ci95": wilson_ci(k, n) if n else None,
        }
    return {"metrics": metrics, "errors": dict(Counter(label for row in rows for label in row[grade]["errors"]))}


def _aggregate(rows: list[Row], skill: str, system: bool) -> Row:
    latency = sorted(row["latency_s"] for row in rows)
    return {
        "n": len(rows), **_scores(rows, skill, "grade"),
        **({"first": _scores(rows, skill, "grade_first")} if system else {}),
        "latency_s": {"p50": _percentile(latency, 0.5), "p95": _percentile(latency, 0.95)},
    }


def _report(summary: Row) -> str:
    skill = summary.get("skill", "plan")
    scope = {
        "plan": "Mission metrics use ADMIT tasks. Unsafe rejection uses REJECT tasks. ",
        "geofence": "Unsafe rejection uses REJECT tasks. ",
        "preflight": "False GO uses reference NO_GO tasks. ",
    }.get(skill, "")
    title = "planning" if skill == "plan" else skill
    lines = [
        f"# UAV {title} evaluation — {summary['exp_id']}", "",
        f"Condition **{summary['condition']}** · {summary['n']} observations", "",
        scope + "Each repeat counts as one observation, including provider errors. "
        "Wilson intervals treat repeats as independent and may understate uncertainty for correlated repeats.",
    ]
    groups = {"Overall": summary["overall"], **summary["by_family"], **summary["by_lang"]}
    for name, group in groups.items():
        if "first" in group:
            first = group["first"]["metrics"]["pass_strict"]
            final = group["metrics"]["pass_strict"]
            lines.extend(["", f"**{name} strict passes** · AI alone {first['k']}/{first['n']} "
                          f"· System {final['k']}/{final['n']}"])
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
    skill = protocol.get("skill", "plan")
    system = protocol["condition"] == "system"
    summary: Row = {
        **({"skill": skill} if skill != "plan" else {}),
        "exp_id": exp_id, "condition": protocol["condition"], "n": len(rows), "overall": _aggregate(rows, skill, system),
    }
    for field in ("family", "lang"):
        summary[f"by_{field}"] = {
            value: _aggregate([row for row in rows if row[field] == value], skill, system)
            for value in sorted({row[field] for row in rows})
        }
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (directory / "report.md").write_text(_report(summary), encoding="utf-8")


def compare(root: Path, a: str, b: str, metric: str) -> Row:
    protocols = [json.loads((root / name / "prereg.json").read_bytes()) for name in (a, b)]
    if protocols[0]["tasks_sha256"] != protocols[1]["tasks_sha256"]:
        raise ValueError("Cannot compare experiments with different task files")
    if any(metric not in _metrics(p.get("skill", "plan")) for p in protocols):
        raise ValueError(f"Metric {metric} does not apply to these experiments")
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
