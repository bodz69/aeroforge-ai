"""MU17a and MU18 local pilots. Only the explicit 'run' command calls a model. Keep outputs outside Git."""

import argparse
import gzip
import hashlib
import json
import math
from dataclasses import replace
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
    from . import real_log_columns as columns, real_log_review as skill
else:
    import real_log_columns as columns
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


def request(row, role, sheet=skill):
    return ModelRequest(
        PROFILE, [{"role": "system", "content": role}, {"role": "user", "content": sheet.message(row)}],
        skill.NAME, [], ModelBudget(32768 - skill.MAX_OUTPUT, skill.MAX_OUTPUT, 900),
        ModelTrace(row["task_id"], 1),
    )


def estimate(messages):
    text = "\n".join(m["content"] for m in messages)
    chars = sum(len(json.dumps(m, ensure_ascii=False, separators=(",", ":"))) for m in messages)
    return max(skill.tokens(text), (chars + 3) // 4)


def budget(rows, role, sheet=skill):
    largest = max(estimate(request(row, role, sheet).messages) for row in rows)
    print(f"{rows[0]['split']} flights {len(rows)}, longest prompt {largest} + {skill.MAX_OUTPUT} output")
    if largest + skill.MAX_OUTPUT >= 32768:
        raise ValueError("Context budget exceeded")


def detect(rows, sheet=skill):
    for row in rows:
        output = sheet.solve(row["input"])
        validate(output, SCHEMA)
        if skill.tokens(json.dumps(output, ensure_ascii=False)) > skill.MAX_OUTPUT:
            raise ValueError("Sheet exceeds output budget")
        if sheet is columns:
            old = skill.solve(row["input"])
            if (columns.violations(output, row["input"]) or columns.original_violations(old)
                    or any(output[k] != old[k] for k in ("evidence", "label", "time_s"))
                    or output["sheet"]["broken"] != old["sheet"]["broken"]):
                raise ValueError("Inconsistent solver or disagreement with MU17a")
        yield row, output, None


def repair_request(original, answer, issues):
    feedback = "\n".join(issues[:6]) + "\nRecheck the entire request and return a corrected answer."
    previous = dict(role="assistant", content=json.dumps(answer, ensure_ascii=False))
    messages = [*original.messages, previous, dict(role="user", content=feedback)]
    if estimate(messages) + skill.MAX_OUTPUT >= 32768:
        del messages[-2]  # Fresh repair as in MU8.
    if estimate(messages) + skill.MAX_OUTPUT >= 32768:
        raise BudgetExceeded("Repair would exceed context")
    return replace(original, messages=messages, trace=ModelTrace(original.trace.task_id, 2))


def attempt(gateway, path, key, make_request):
    if path.exists():
        result = json.loads(path.read_bytes())
        if result["task_id"] != key:
            raise ValueError("Mismatched pilot record")
    elif gateway is not None:
        started = monotonic()
        output = error = None
        try:
            output = gateway.call(make_request(), repair_invalid=False).parsed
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
    return result["output"], result["error"]


def pilot(rows, role, out, *, run=False, sheet=skill, repairs=None):
    """Keep the MU17a manifest and first records readable. Checkpoint repairs separately."""
    rows = [row for row in rows if f"\nUser: {sheet.message(row)}\nAnswer: " not in role]
    if not rows:
        raise ValueError("All pilot inputs are role examples")
    registry = ModelRegistry.load()
    settings = [role, SCHEMA, PROFILE, registry.sha256, skill.MAX_OUTPUT, rows]
    if sheet is columns:
        settings.append("MU18 columns with one consistency repair")
    contract = digest(settings)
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
        original = request(row, role, sheet)
        answer, error = attempt(gateway, out / f"{key}.json", key, lambda: original)
        if sheet is columns and not error:
            issues = columns.violations(answer, row["input"])
            if issues:
                repaired, failure = attempt(gateway, out / f"{key}.repair.json", key,
                                            lambda: repair_request(original, answer, issues))
                if repairs is not None:
                    repairs[key] = (repaired, failure)
        yield row, answer, error


def summarize(observations, sheet, repairs):
    observations = list(observations)
    print("FIRST")
    report(observations)
    flagged = right = failed = 0
    final = []
    for row, answer, error in observations:
        if not error and (row["task_id"] in repairs if sheet is columns else columns.original_violations(answer)):
            flagged += 1
            right += skill.grade(row, answer)["pass_strict"]
        if row["task_id"] in repairs:
            revised, failure = repairs[row["task_id"]]
            if failure:
                failed += 1
            else:
                answer = revised
        final.append((row, answer, error))
    print(f"flagged {flagged}: strict right {right}, wrong {flagged - right}")
    if sheet is columns:
        print(f"AFTER REPAIR ({len(repairs)} attempts, {failed} failed, first retained on failure)")
        report(final)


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
    parser.add_argument("--sheet", choices=("v1", "v2"), default="v1", help="v1 MU17a or v2 MU18 columns")
    args = parser.parse_args()
    sheet = columns if args.sheet == "v2" else skill
    if (args.action in ("run", "score")) != (args.out is not None):
        parser.error("Only run and score require a result directory")
    if args.action == "examples" and args.folder.name != "train":
        parser.error("Examples require train")
    rows = build(args.folder)
    if args.action == "examples":
        role = sheet.examples(rows, SCHEMA)
        budget(rows, role, sheet)
        args.role.write_text(role, encoding="utf-8")
        return
    role = args.role.read_text(encoding="utf-8")
    if not role.startswith(sheet.INSTRUCTION):
        parser.error("Role does not match --sheet")
    budget(rows, role, sheet)
    if args.action == "detect":
        report(detect(rows, sheet))
    else:
        repairs = {}
        results = pilot(rows, role, args.out, run=args.action == "run", sheet=sheet, repairs=repairs)
        summarize(results, sheet, repairs)


if __name__ == "__main__":
    main()
