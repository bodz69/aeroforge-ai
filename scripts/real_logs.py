"""MU17a local pilot. Only the explicit 'run' command calls a model. Keep outputs outside Git."""

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
from time import monotonic

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.model_schema import load_schema, validate
from aeroforge.domain.model import (
    BudgetExceeded, InvalidStructuredOutput, ModelBudget, ModelRequest, ModelTimeout, ModelTrace, ProviderError,
)
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider

if __package__:
    from . import real_log_review as skill
else:
    import real_log_review as skill

HERE = Path(__file__).resolve().parent
PROFILE = "precise_qwen35"
SCHEMA = load_schema(HERE, skill.NAME)
GOALS = ("Find the fault and when it started.", "Tìm lỗi và thời điểm bắt đầu trong nhật ký bay.")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def proposed_subset(flight):
    """For reporting only. Neither view nor solver sees these injection parameters."""
    label = flight["label"]
    if label == "NO_FAULT":
        return True
    control = flight.get("control_last")
    if not control:
        return False
    mode = int(control[1])
    params = list(map(float, control[2:]))
    if label == "MOTOR":
        return (mode == 1 and flight["fault_full_s"] == flight["fault_start_s"]
                and min(params[:4]) <= 0.85)
    if label == "GPS":
        return ((mode == 4 and max(map(abs, params[:2])) >= 5)
                or (mode == 3 and max(params[1], params[3]) >= 50))
    if label == "BAROMETER":
        return ((mode == 4 and (params[0] <= 0.998 or params[0] >= 1.002))
                or (mode == 3 and params[1] >= 10))
    if label == "ACCELEROMETER":
        return mode == 4 and (params[2] <= 0.95 or params[2] >= 1.05)
    if label == "MAGNETOMETER":
        return ((mode == 4 and (params[2] <= 0.8 or params[2] >= 1.2))
                or (mode == 3 and max(params[1::2]) >= 0.15))
    return False


def build(folder):
    if folder.name not in ("train", "dev"):
        raise ValueError("Give a train or dev folder")
    rows = []
    for path in sorted(folder.glob("*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as source:
            flight = json.load(source)
        label, start = flight["label"], flight["fault_start_s"]
        if flight["part"] != folder.name or label not in skill.LABELS:
            raise ValueError("Unexpected split or label")
        if not (start is None if label == "NO_FAULT" else type(start) in (int, float) and math.isfinite(start)):
            raise ValueError("Invalid reference onset")
        task_id = digest([folder.name, path.name])
        rows.append(dict(task_id=task_id, split=folder.name, skill=skill.NAME,
                         goal=GOALS[int(task_id[0], 16) % 2], input=skill.view(flight["table"]),
                         reference=dict(label=label, time_s=start), subset=proposed_subset(flight)))
    if not rows:
        raise ValueError("No *.json.gz flights")
    return sorted(rows, key=lambda row: row["task_id"])


def request(row, role):
    return ModelRequest(
        PROFILE, [{"role": "system", "content": role}, {"role": "user", "content": skill.message(row)}],
        skill.NAME, [], ModelBudget(32768 - skill.MAX_OUTPUT, skill.MAX_OUTPUT, 900),
        ModelTrace(row["task_id"], 1),
    )


def budget(rows, role):
    largest = max(skill.tokens(role + "\n" + skill.message(row)) for row in rows)
    print(f"{rows[0]['split']} flights {len(rows)}, longest prompt {largest} + {skill.MAX_OUTPUT} output")
    if largest + skill.MAX_OUTPUT >= 32768:
        raise ValueError("Context budget exceeded")


def detect(rows):
    for row in rows:
        output = skill.solve(row["input"])
        validate(output, SCHEMA)
        if skill.tokens(json.dumps(output, ensure_ascii=False)) > skill.MAX_OUTPUT:
            raise ValueError("Sheet exceeds output budget")
        yield row, output, None


def pilot(rows, role, out, *, run=False):
    """Resume complete responses only. Reject changes to the data, prompt, schema or profile."""
    # Never score a model on a demonstration included verbatim in its role.
    rows = [row for row in rows if f"\nUser: {skill.message(row)}\nAnswer: " not in role]
    if not rows:
        raise ValueError("All pilot inputs are role examples")
    registry = ModelRegistry.load()
    contract = digest([role, SCHEMA, PROFILE, registry.sha256, skill.MAX_OUTPUT, rows])
    manifest = out / "protocol.json"
    if not manifest.exists():
        if not run or (out.exists() and any(out.iterdir())):
            raise ValueError("Missing pilot protocol")
        out.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"digest": contract}))
    if json.loads(manifest.read_bytes())["digest"] != contract:
        raise ValueError("Pilot changed, use a new output directory")
    gateway = Gateway(registry, {"ollama": OllamaProvider()}, lambda _: None, schema_dir=HERE) if run else None
    for row in rows:
        key = row["task_id"]
        path = out / f"{key}.json"
        if path.exists():
            result = json.loads(path.read_bytes())
            if result["task_id"] != key:
                raise ValueError("Mismatched pilot record")
        elif gateway is not None:
            started = monotonic()
            output = error = None
            try:
                output = gateway.call(request(row, role), repair_invalid=False).parsed
            except (BudgetExceeded, InvalidStructuredOutput, ModelTimeout, ProviderError) as exc:
                error = type(exc).__name__
            result = dict(task_id=key, output=output, error=error, latency_s=monotonic() - started)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            tmp.replace(path)
        else:
            raise ValueError("Incomplete pilot, resume with run")
        if not result["error"]:
            validate(result["output"], SCHEMA)
        yield row, result["output"], result["error"]


def report(observations):
    counts = {label: [0, 0, 0] for label in [*skill.LABELS, "ALL", "SUBSET"]}
    alarms = clean = 0
    for row, output, error in observations:
        grade = skill.grade(row, output, error)
        ref = row["reference"]
        label = ref["label"]
        for key in [label, "ALL"] + (["SUBSET"] if row["subset"] else []):
            tally = counts[key]
            tally[0] += 1
            tally[1] += grade["pass_relaxed"]
            tally[2] += grade["pass_strict"]
        guess = output or {}
        if label == "NO_FAULT":
            clean += 1
            alarms += int(not error and guess.get("label") in skill.LABELS[:-1])
        if not grade["pass_strict"]:
            print("ERROR", row["task_id"][:12], label, ref["time_s"], "got", guess.get("label"),
                  guess.get("time_s"), grade["errors"][0], flush=True)
    print("label flights correct strict")
    for key, values in counts.items():
        print(key, *values)
    print(f"false alarms {alarms}/{clean}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("examples", "detect", "run", "score"))
    parser.add_argument("folder", type=Path, help="one train or dev folder of reduced files")
    parser.add_argument("role", type=Path, help="private role file written by examples, read by other commands")
    parser.add_argument("out", type=Path, nargs="?", help="resumable result directory for run and score")
    args = parser.parse_args()
    if (args.action in ("run", "score")) != (args.out is not None):
        parser.error("Only run and score require a result directory")
    if args.action == "examples" and args.folder.name != "train":
        parser.error("Examples require train")
    rows = build(args.folder)
    if args.action == "examples":
        role = skill.examples(rows, SCHEMA)
        budget(rows, role)
        args.role.write_text(role, encoding="utf-8")
        return
    role = args.role.read_text(encoding="utf-8")
    budget(rows, role)
    if args.action == "detect":
        report(detect(rows))
    else:
        report(pilot(rows, role, args.out, run=args.action == "run"))


if __name__ == "__main__":
    main()
