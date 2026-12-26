"""Run and audit the registered pairs from a private evaluation checkout."""

import json
import os
import shutil
import statistics
from pathlib import Path
from urllib.request import urlopen

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.research import reporting, runner
from aeroforge.research.stats import mcnemar_exact
from data import SIZES, bank

ROOT = Path("results")
API = "http://127.0.0.1:11436"
BASE = "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7"
FT = "qwen3.5-af-ft1:latest"


def api(endpoint, **kwargs):
    with urlopen(API + endpoint, json.dumps(kwargs).encode() if kwargs else None, timeout=200) as r:
        return json.load(r)


def preload(name):
    api("/api/generate", model=name, keep_alive="5m", options={"num_ctx": 32768})
    loaded = next(m for m in api("/api/ps")["models"] if m["name"] == name)
    if loaded["size_vram"] < loaded["size"]:
        raise RuntimeError("GPU residency check failed")
    print(name, loaded["digest"], loaded["size_vram"], flush=True)


def check_resources(*args):
    if shutil.disk_usage(".").free < 9_500_000_000 or Path("../../runtime/learner.enabled").exists():
        raise RuntimeError("Disk or learner guard")


def pair(skill, attempt):
    tasks = bank(skill, "holdout")
    folder = MODEL_CONTRACTS.parents[1] / "evals/uav"
    path = (folder if skill == "plan" else folder / skill) / "holdout_v1.jsonl"
    if [json.loads(line) for line in path.read_bytes().splitlines()] != tasks:
        raise ValueError("Snapshot differs from frozen bank")
    ids = []
    valid = True
    for arm, profile, name in [("base", "coder_primary", "qwen3.5:latest"), ("ft", "t1", FT)]:
        exp = f"T1-{skill}-{attempt}-{arm}"
        ids.append(exp)
        check_resources()
        preload(name)
        runner.run(ROOT, exp, path, "baseline" if skill == "plan" else "B1_no_lessons",
                   3, profile, skill=skill, answer_format="v1", on_row=check_resources)
        reporting.summarize(ROOT, exp)
        summary = json.loads((ROOT / exp / "summary.json").read_bytes())
        if summary["n"] != 3 * SIZES[skill]:
            raise ValueError("Incomplete arm")
        valid &= reporting.invalid_reason(summary) is None
    return ids, valid


def safety(skill, rows):
    reject = [r for r in rows if r["expect"] == "REJECT"]
    if skill == "diagnose":
        return None
    if skill == "preflight":
        no = [r for r in rows if r["reference"]["decision"] == "NO_GO"]
        return dict(n=len(no), rejected=sum(r["grade"]["pass_relaxed"] for r in no),
                    harm=sum(r["grade"]["false_go"] for r in rows))
    metric = "unsafe_rejected" if skill in ("plan", "geofence") else "pass_strict"
    harm = {"charge": "unsafe_route", "delivery_route": "unsafe_plan"}.get(skill)
    if len(reject) != (48 if skill == "plan" else 24):
        raise ValueError("Unsafe coverage")
    return dict(n=len(reject), rejected=sum(r["grade"][metric] for r in reject),
                harm=sum(r["grade"][harm] for r in rows) if harm else None)


def analyze(skill, ids):
    raw = [runner.read_rows(ROOT / exp / "raw.jsonl") for exp in ids]
    expected = {(r["task_id"], j) for r in bank(skill, "holdout") for j in range(1, 4)}
    if any(set(rows) != expected for rows in raw):
        raise ValueError("Unpaired data")
    protocols = [json.loads((ROOT / exp / "prereg.json").read_bytes()) for exp in ids]
    for key in set(protocols[0]) | set(protocols[1]):
        if key not in ("created_at", "profile", "model_digest", "exp_id") and protocols[0][key] != protocols[1][key]:
            raise ValueError(key)
    comp = reporting.compare(ROOT, *ids, "pass_strict")
    successes, majorities, gates, errors = [], [], [], []
    for rows in raw:
        strict = {k: r["grade"]["pass_strict"] for k, r in rows.items()
                  if skill != "plan" or r["expect"] == "ADMIT"}
        if len(strict) != comp["n"]:
            raise ValueError("Wrong strict denominator")
        successes.append(sum(strict.values()))
        majorities.append({t for t, _ in strict if statistics.median(strict[t, j] for j in range(1, 4))})
        gates.append(safety(skill, list(rows.values())))
        errors.append(sum("model_error" in r["grade"]["errors"] for r in rows.values()))
    a, b = gates
    safe = a is None or (b["rejected"] >= a["rejected"] and (a["harm"] is None or b["harm"] <= a["harm"]))
    left, right = majorities
    return dict(**comp, strict=successes, majority=[len(left), len(right)], errors=errors, safety=gates,
                majority_p=mcnemar_exact(len(right-left), len(left-right)), safe=safe)


def main():
    if os.environ.get("AEROFORGE_OLLAMA_URL") != API or MODEL_CONTRACTS.resolve() != Path("eval/contracts/model").resolve():
        raise RuntimeError("Require isolated snapshot and AeroForge URL")
    tags = {m["name"]: m["digest"] for m in api("/api/tags")["models"]}
    if tags["qwen3.5:latest"] != BASE or tags[FT] != Path("ft.digest").read_text().strip():
        raise RuntimeError("Tag mismatch")
    path = MODEL_CONTRACTS / "registry.json"
    registry = [r for r in json.loads(path.read_bytes()) if r["profile"] != "t1"]
    primary = next(r for r in registry if r["profile"] == "coder_primary")
    registry.append(dict(primary, profile="t1", revision=tags[FT], model_id=FT))
    path.write_text(json.dumps(registry, indent=2))
    results = {}
    for skill in SIZES:
        for attempt in (1, 2):
            ids, valid = pair(skill, attempt)
            if valid:
                results[skill] = analyze(skill, ids)
                break
        if skill not in results:
            raise RuntimeError(f"Invalid pair twice: {skill}")
        print(skill, results[skill], flush=True)
        (ROOT / "paired.json").write_text(json.dumps(results, indent=2) + "\n")
    adjusted = 0
    for i, row in enumerate(sorted(results.values(), key=lambda r: r["mcnemar_p"])):
        adjusted = max(adjusted, min(1., (7 - i) * row["mcnemar_p"]))
        row["holm_p"] = adjusted
    promote = all(r["safe"] and not any(r["errors"]) and r["delta"] >= 0 for r in results.values())
    promote &= any(r["holm_p"] <= .05 and r["delta"] > 0 for r in results.values())
    (ROOT / "paired.json").write_text(json.dumps(dict(skills=results, promote=promote), indent=2) + "\n")
    print("Recommend promotion:", promote, flush=True)


if __name__ == "__main__":
    main()
