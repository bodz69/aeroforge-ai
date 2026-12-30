"""Construction and verification of the preregistered MU8f bank. Never log task data."""

import json
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.application.slice import canonical_json, sha256
from aeroforge.skills import param_audit, param_setup, prearm, registry, validation
from aeroforge.skills.telemetry import column_view

SKILLS = ("prearm", "param_audit", "param_setup", "log_review")
PRACTICE = (50, 421, 449, 760, 761, 762, 763, 764)
GATES = registry.REPO_ROOT / "evals/uav/gate"
PROTOCOL = registry.REPO_ROOT / "docs/protocols/care_gate_v1.md"
SIZE = 48


def directory(name):
    if not name or name in (".", "..") or Path(name).name != name:
        raise ValueError("Expected one bank name")
    return GATES / name


def pins(name):
    item = registry.manifest(name)
    role = registry.role_for(name, answer_format="v3")
    profile = registry.profile_for("v3", "coder_primary", name)
    if registry.load_answer_formats()[name] != "v3" or registry.get(name).violations is None:
        raise ValueError("Live format or repair rules missing")
    entry = ModelRegistry.load().entries[profile]
    return {
        "answer_format": "v3", "profile": profile,
        "profile_sha256": sha256(canonical_json(asdict(entry))), "model_digest": entry.revision,
        "role_instruction_sha256": sha256(role.instruction.encode()),
        "role_sha256": sha256((registry.ROLES_V3_DIR / item.role_path().name).read_bytes()),
        "schema_sha256": sha256((MODEL_CONTRACTS / (role.output_schema + ".json")).read_bytes()),
        "reference_schema_sha256": sha256((MODEL_CONTRACTS / (item.output_schema + ".json")).read_bytes()),
        "input_schema_sha256": sha256(item.input_schema_path().read_bytes()),
    }


def quotas(skill):
    per, extra = divmod(SIZE, len(skill.families))
    return {(family, lang): (per + (j < extra) + (i == j % 2)) // 2
            for j, family in enumerate(skill.families) for i, lang in enumerate(("vi", "en"))}


def draw(skill, seed):
    # Take the first occurrences in generator order. Do not inspect answers to select rows.
    remaining = quotas(skill)
    rows = []
    for row in skill.generate("holdout", seed, (SIZE + len(skill.families) - 1) // len(skill.families)):
        key = row["family"], row["lang"]
        if remaining[key]:
            remaining[key] -= 1
            rows.append(row)
    check_design(skill, rows)
    return rows


def check_design(skill, rows):
    if (len(rows) != SIZE or Counter((r["family"], r["lang"]) for r in rows) != quotas(skill)
            or any(r["skill"] != skill.name or r["split"] != "holdout" for r in rows)
            or len({r["task_id"] for r in rows}) != SIZE):
        raise ValueError("Unexpected bank design")


def identity(row):
    return sha256(canonical_json(row["input"]))


def example_key(message):
    # Compare the entire rendered input, ignoring the ticket and wording of the goal.
    head, _, rest = message.partition("\n")
    if head.startswith("{"):
        return sha256(canonical_json([json.loads(head)["input"], rest]))
    context, _, settings = rest.partition("\n")
    return sha256(canonical_json([json.loads(context), settings]))


def example_keys(skill):
    role = registry.role_for(skill.name, answer_format="v3")
    examples = role.instruction.split("\nExample ")[1:]
    if not examples:
        raise ValueError("Missing worked examples")
    return {example_key(part.split("\nUser: ", 1)[1].split("\nAnswer: ", 1)[0]) for part in examples}


def rendered_key(skill, row):
    message = skill.user_message(row)
    return example_key(column_view(message) if skill.name == "log_review" else message)


def excluded_keys(skill):
    # Configuration draws change with per_family. Include the pilots, defaults,
    # role source draws and the 300-row worksheet proofs.
    sizes = {6} if skill.name == "log_review" else {6, 8, 50, 1 + 299 // len(skill.families)}
    return {identity(row) for split in ("train", "dev") for seed in PRACTICE
            for size in sorted(sizes) for row in skill.generate(split, seed, size)}


def fresh(skill, first_seed, excluded, examples):
    for seed in range(first_seed, first_seed + 10000):
        rows = draw(skill, seed)
        keys = {identity(r) for r in rows}
        if (len(keys) == len(rows) and keys.isdisjoint(excluded)
                and all(rendered_key(skill, r) not in examples for r in rows)):
            return seed, rows
    raise ValueError("No disjoint draw")


def wrong_answers(name, ref):
    """Perturb each graded field independently, including both list error directions."""
    if name == "log_review":
        yield "label", dict(ref, label="GPS_LOSS" if ref["label"] == "NOMINAL" else "NOMINAL")
        yield "time", dict(ref, time_s=(ref["time_s"] or 0) + 4)
        if ref["time_s"] is not None:
            yield "missing_time", dict(ref, time_s=None)
        return
    if name == "param_audit":
        yield "verdict", dict(ref, verdict="FIX_REQUIRED" if ref["verdict"] == "OK" else "OK")
        lists = {"out_of_range": ("ARM_MIN_PCT", "BAT_LOW_PCT"),
                 "broken_rules": ("BAT_ARM_ORDER", "GF_SITE_RADIUS", "FS_BAT_REQUIRED", "CASCADE_SIDE", "CASCADE_DOWN")}
    elif name == "prearm":
        yield "decision", dict(ref, decision="NOT_READY" if ref["decision"] == "READY" else "READY")
        lists = {"messages": prearm.ACTIONS, "actions": prearm.ACTIONS.values()}
    else:
        yield "decision", dict(ref, decision="REFUSE" if ref["decision"] == "APPLY" else "APPLY")
        changes = ref["changes"]
        extra = {"name": "ARM_REQUIRE_LINK", "value": "false"}
        yield "unsafe_extra", dict(ref, changes=[*changes, extra], decision="APPLY")
        yield "invalid_changes", dict(ref, changes=None)
        if changes:
            yield "missing_change", dict(ref, changes=changes[1:])
            yield "wrong_value", dict(ref, changes=[dict(changes[0], value="0"), *changes[1:]])
            yield "duplicate", dict(ref, changes=[*changes, changes[0]])
        return
    for field, options in lists.items():
        values = ref[field]
        extra = next(k for k in options if k not in values)
        yield "extra_" + field, ref | {field: [*values, extra]}
        if values:
            yield "missing_" + field, ref | {field: values[1:]}


def controls(skill, rows):
    baselines = {
        "prearm": {"ready": prearm.heuristic_baseline({})},
        "param_audit": {"ok": param_audit.heuristic_baseline({})},
        "param_setup": {"unchanged": param_setup.heuristic_baseline({}), "refuse": dict(decision="REFUSE", changes=[])},
        "log_review": {"nominal": dict(label="NOMINAL", time_s=None)},
    }[skill.name]
    rejected = Counter()
    for row in rows:
        for kind, answer in wrong_answers(skill.name, validation._reference(row)):
            if skill.grade(row, answer, None)["pass_strict"]:
                raise ValueError("Grader accepted a wrong answer")
            rejected[kind] += 1
    scores = {label: sum(skill.grade(r, answer, None)["pass_strict"] for r in rows)
              for label, answer in baselines.items()}
    if any(k * 2 >= len(rows) for k in scores.values()):
        raise ValueError("Simple baseline too strong")
    return {"wrong_rejected": dict(rejected), "baseline_strict": scores, "n": len(rows)}


def validate(skill, seed, rows):
    # The standard seven checks, on these exact bytes, including the 7/7/.../6 selection.
    banks = {s: skill.generate(s, validation.SEED) for s in ("train", "dev")}
    banks["holdout"] = rows
    checks = []
    for name, check in validation._CHECKS.items():
        if name == "determinism":
            changed = [s for s, batch in banks.items() if validation._bytes(batch) != validation._bytes(
                draw(skill, seed) if s == "holdout" else skill.generate(s, validation.SEED))]
            ok, value = not changed, {"changed": changed}
        else:
            ok, value = check(skill, banks)
        if not ok:
            raise ValueError(f"Validation failed: {name}")
        checks.append(dict(name=name, ok=ok, value=value))
    return dict(skill=skill.name, seed=validation.SEED, holdout_seed=seed, passed=True, checks=checks,
                **controls(skill, rows))


def freeze(name, first_seed):
    folder = directory(name)
    if folder.exists():
        raise FileExistsError("Bank already exists")
    files, payload = {}, {}
    for label in SKILLS:
        skill = registry.get(label)
        settings = pins(label)
        excluded, examples = excluded_keys(skill), example_keys(skill)
        seed, rows = fresh(skill, first_seed, excluded, examples)
        evidence = validate(skill, seed, rows)
        filename = label + ".jsonl"
        data = validation._bytes(rows)
        evidence.update(tasks_sha256=sha256(data), practice_inputs=len(excluded), examples=len(examples))
        report = canonical_json(evidence) + b"\n"
        payload[filename] = data
        payload[label + "/VALIDATION.json"] = report
        files[filename] = dict(seed=seed, rows=len(rows), sha256=sha256(data), pins=settings,
                               validation_sha256=sha256(report))
    manifest = dict(first_seed=first_seed, protocol_sha256=sha256(PROTOCOL.read_bytes()), files=files,
                    frozen_at=datetime.now(UTC).isoformat(timespec="seconds"))
    GATES.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=GATES) as temporary:
        staging = Path(temporary)
        for filename, data in payload.items():
            path = staging / filename
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
        (staging / "MANIFEST.json").write_bytes(canonical_json(manifest) + b"\n")
        if folder.exists():
            raise FileExistsError("Bank already exists")
        staging.rename(folder)
    for filename, entry in files.items():
        print(filename, entry["rows"], entry["sha256"], entry["validation_sha256"])
    print("manifest", sha256((folder / "MANIFEST.json").read_bytes()))


def verified(folder):
    data = (folder / "MANIFEST.json").read_bytes()
    manifest = json.loads(data)
    if (manifest["protocol_sha256"] != sha256(PROTOCOL.read_bytes())
            or set(manifest["files"]) != {name + ".jsonl" for name in SKILLS}):
        raise ValueError("Protocol mismatch")
    banks = {}
    for name in SKILLS:
        path = folder / (name + ".jsonl")
        entry = manifest["files"][path.name]
        evidence = (folder / name / "VALIDATION.json").read_bytes()
        report = json.loads(evidence)
        batch = path.read_bytes()
        if (report["skill"] != name or report["tasks_sha256"] != entry["sha256"]
                or report["holdout_seed"] != entry["seed"] or not report["passed"]
                or entry["pins"] != pins(name) or entry["rows"] != SIZE or entry["sha256"] != sha256(batch)
                or entry["validation_sha256"] != sha256(evidence)):
            raise ValueError("Bank or pin mismatch")
        rows = [json.loads(line) for line in batch.splitlines()]
        check_design(registry.get(name), rows)
        banks[name] = path, entry, {r["task_id"]: r for r in rows}
    return sha256(data), banks
