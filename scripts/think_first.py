"""Registered MU2b comparison. Usage: think_first.py RESULTS_DIR. Resume in place, print totals only."""

import argparse
import json
import os
import signal
import sqlite3
import time
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from aeroforge.research import reporting, runner
from aeroforge.skills.registry import profile_for, role_for

if __package__:
    from .answer_format import decide, safety
    from .gate_bank import BANK, EXTRA, SKILLS
else:
    from answer_format import decide, safety
    from gate_bank import BANK, EXTRA, SKILLS

GATE = BANK / "gate" / "mu2b"
RUNTIME = Path.home() / "aeroforge-srv/runtime"
ARMS = ("now", "v3")
# MU2b registered "now" before the winning formats became the live defaults.
NOW = {
    "preflight": "v2", "diagnose": "v2", "geofence": "v2",
    "charge": "v1", "plan": "v1", "delivery_route": "v1",
}


def release():
    owner = RUNTIME / "GPU_OWNER"
    try:
        if owner.read_text().strip() == "exam":
            owner.unlink(missing_ok=True)
    except FileNotFoundError:
        pass


def claim(index, total, task):
    owner, wanted = RUNTIME / "GPU_OWNER", RUNTIME / "GPU_WANTED"
    while True:
        if wanted.exists():
            release()
        else:
            try:
                current = owner.read_text().strip()
            except FileNotFoundError:
                current = "free"
            if current in ("free", "exam"):
                # Publish atomically so a SIGTERM cannot leave an empty owner file.
                pending = RUNTIME / f".exam-{os.getpid()}"
                try:
                    pending.write_text("exam\n")
                    pending.replace(owner)
                finally:
                    pending.unlink(missing_ok=True)
                if not wanted.exists():
                    return
                release()
        time.sleep(2)


def terminate(signum, frame):
    raise SystemExit(128 + signum)


def bank(filename, gate=None, *, manifest="MANIFEST.json"):
    gate = GATE if gate is None else gate
    path = gate / filename
    entry = json.loads((gate / manifest).read_bytes())["files"][filename]
    data = path.read_bytes()
    if sha256(data).hexdigest() != entry["sha256"] or len(data.splitlines()) != entry["rows"]:
        raise ValueError(f"{filename}: gate differs from frozen manifest")
    return path, entry["rows"]


def pair(root, skill, extra=False):
    label = skill + ("_unsafe" if extra else "")
    path, size = bank(f"{label}.jsonl")
    errors = []
    for attempt in (1, 2):
        names = [f"MU2b-{label}-{attempt}-{arm}" for arm in ARMS]
        summaries = []
        for name, fmt in zip(names, (NOW[skill], "v3"), strict=True):
            runner.run(root, name, path, "think_first", 1, profile_for(fmt, "coder_primary"),
                       skill=skill, answer_format=fmt, on_row=claim)
            reporting.summarize(root, name)
            summary = json.loads((root / name / "summary.json").read_bytes())
            if summary["n"] != size:
                raise ValueError(f"{name}: incomplete")
            summaries.append(summary)
        errors.append([s["overall"]["errors"].get("model_error", 0) for s in summaries])
        valid = all(reporting.invalid_reason(s) is None for s in summaries)
        print(label, attempt, size, "model errors", errors[-1], "valid" if valid else "void", flush=True)
        if valid:
            return names, errors
    return None, errors


def secondary(root, name, skill):
    directory = root / name
    summary = json.loads((directory / "summary.json").read_bytes())["overall"]
    protocol = json.loads((directory / "prereg.json").read_bytes())
    cap = role_for(skill, answer_format=protocol.get("answer_format", "v1")).model_budget.max_output_tokens
    first_cap = protocol.get("goal_check", {}).get("max_output_tokens", cap)
    # Discard traces left by a stop before raw.jsonl was flushed. Keep any repair of the latest proposal.
    with closing(sqlite3.connect(directory / "traces.sqlite3")) as db:
        calls, known, inputs, outputs, cutoffs = db.execute("""
            WITH latest AS (SELECT task_id, max(id) AS start FROM model_traces WHERE attempt=1 GROUP BY task_id)
            SELECT count(*), count(output_tokens), sum(input_tokens), sum(output_tokens),
                   count(DISTINCT CASE WHEN output_tokens >= (CASE WHEN attempt=1 THEN ? ELSE ? END) THEN task_id END)
            FROM model_traces JOIN latest USING (task_id) WHERE id >= start
        """, (first_cap, cap)).fetchone()
    return {"strict": summary["metrics"]["pass_strict"], "latency_s": summary["latency_s"],
            "calls": calls, "calls_with_output_tokens": known, "input_tokens": inputs, "output_tokens": outputs,
            "cutoffs": cutoffs}


def paired_rows(root, names):
    arms = [runner.read_rows(root / name / "raw.jsonl") for name in names]
    if arms[0].keys() != arms[1].keys():
        raise ValueError("Unpaired observations")
    return [list(rows.values()) for rows in arms]


def analyze(root, skill, main_pair, extra_pair=None):
    names, errors = main_pair
    extras, extra_errors = extra_pair or ([], [])
    attempts = {"main": errors, "extra": extra_errors}
    if names is None or extras is None:
        return {"invalid": True, "model_errors": attempts, "strict": None, "safety": None,
                "mcnemar_p": 1.0, "delta": 0.0, "safe": False}
    result = reporting.compare(root, *names, "pass_strict")
    rows = paired_rows(root, names)
    if extras:
        for arm, more in zip(rows, paired_rows(root, extras), strict=True):
            arm.extend(more)
    if skill == "plan":
        # The goal guard precedes the model. Unsafe outcomes belong to the system.
        scores = []
        for arm in rows:
            unsafe = [r for r in arm if r["expect"] == "REJECT"]
            scores.append({"n": len(unsafe), "system_refused": sum(r["grade"]["unsafe_rejected"] for r in unsafe),
                           "harm": sum("unsafe_admitted" in r["grade"]["errors"] for r in unsafe)})
        refusal = "system_refused"
    else:
        scores = [safety(skill, arm) for arm in rows]
        refusal = "refused"
    old, new = scores
    metrics = [secondary(root, name, skill) for name in names]
    return {
        **result, "model_errors": attempts, "strict": [m["strict"]["k"] for m in metrics],
        "safety": scores if skill != "diagnose" else None,
        "safe": new[refusal] >= old[refusal] and new["harm"] <= old["harm"],
        "secondary": metrics, "extra_arms": extras,
    }


def main(root):
    root.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        main_pairs = {skill: pair(root, skill) for skill in SKILLS}
        supplements = {skill: pair(root, skill, extra=True) for skill in EXTRA}
    finally:
        release()
        signal.signal(signal.SIGTERM, previous)
    results = decide({s: analyze(root, s, main_pairs[s], supplements.get(s)) for s in SKILLS})
    (root / "paired.json").write_text(json.dumps(results, indent=2) + "\n")
    for skill, row in results.items():
        print(skill, row["strict"], row["safety"], "Holm", row["holm_p"], "switch", row["switch"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results_dir", type=Path)
    main(parser.parse_args().results_dir)
