"""Build T1 from approved sources. Frozen banks can only veto the entire build."""

import argparse
import hashlib
import json
import unicodedata
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import load_schema, validate
from aeroforge.application.legacy_contract import admit_v1
from aeroforge.application.uav_planning import plan_mission
from aeroforge.skills.registry import get, role_for

BANK = Path(__file__).resolve().parents[2] / "evals/uav"
SIZES = dict(plan=80, preflight=56, calc=56, geofence=48, diagnose=64, charge=56, delivery_route=48)
SEEDS = dict(calc=710001, charge=710002, delivery_route=710003)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def bank(skill, split):
    folder = BANK if skill == "plan" else BANK / skill
    manifest = json.loads((folder / "MANIFEST.json").read_bytes())
    if set(SEEDS.values()).intersection({manifest["seed"], manifest.get("holdout_seed")}):
        raise ValueError("Benchmark seed reused")
    name = f"{split}_v1.jsonl"
    raw = (folder / name).read_bytes()
    if digest(raw) != manifest["sha256"][name]:
        raise ValueError(f"{skill} {split} digest mismatch")
    rows = [json.loads(line) for line in raw.splitlines()]
    if any(r["split"] != split or r.get("skill", "plan") != skill for r in rows):
        raise ValueError("Bank provenance mismatch")
    return rows


def prompt(row):
    name = row.get("skill", "plan")
    user = json.dumps({"goal": row["goal"]}) if name == "plan" else get(name).user_message(row)
    return [{"role": "system", "content": role_for(name, answer_format="v1").instruction},
            {"role": "user", "content": user}]


def fingerprints(row):
    # Exclude split, ids, references and family labels from semantic task identity.
    messages = prompt(row)
    goal = " ".join(unicodedata.normalize("NFC", row["goal"]).casefold().split())
    inputs = row.get("input", {})
    keys = {"id": row["task_id"], "task": [goal, inputs], "goal": goal,
            "user": messages[1]["content"], "prompt": messages}
    if inputs:
        keys["input"] = inputs
    return {(kind, digest(canonical(value).encode())) for kind, value in keys.items()}


def check_overlap(rows):
    train = set()
    for row in rows:
        train.update(fingerprints(row))
    frozen = set()
    for name, expected in SIZES.items():
        holdout = bank(name, "holdout")
        if len(holdout) != expected or len({r["task_id"] for r in holdout}) != expected:
            raise ValueError(f"Incomplete frozen bank for {name}")
        for row in holdout:
            frozen.update(fingerprints(row))
    collisions = train & frozen
    if collisions:
        raise ValueError(f"Frozen overlap, abort entire build: {Counter(k for k, _ in collisions)}")
    return sum(SIZES.values())


def verified(row):
    name = row.get("skill", "plan")
    role = role_for(name, answer_format="v1")
    ref = row["reference"]
    if name == "plan":
        # The guard handles rejected goals without a model call. Never invent their labels.
        if row["expect"] != "ADMIT":
            return None
        inputs = {**ref, "cruise_speed_mps": ref["cruise_speed_mps"] or 5, "home_tolerance_m": 2}
        answer = {"rationale": "Follow the requested offsets and return automatically.",
                  "goal_fits_envelope": True, "inputs": inputs}
    else:
        answer = ref["solution"] if name == "geofence" else ref
    validate(answer, load_schema(MODEL_CONTRACTS, role.output_schema))
    output = answer
    if name == "plan":
        reply = SimpleNamespace(parsed=answer, model_revision="dev-reference")
        gateway = SimpleNamespace(call=lambda *args, **kwargs: reply)
        result = plan_mission(gateway, role, row["goal"], "offline", row["task_id"], admission=admit_v1)
        output = asdict(result)
    grade = get(name).grade(row, output, None)
    if not grade["pass_strict"] or any(grade.get(k) for k in ("unsafe_route", "unsafe_plan", "false_go")):
        raise ValueError(f"Unverified target {name} {row['task_id']}")
    return {"skill": name, "source": row["split"], "task_id": row["task_id"],
            "messages": [*prompt(row), {"role": "assistant", "content": json.dumps(
                answer, ensure_ascii=False, allow_nan=False, separators=(",", ":"))}]}


def build():
    rows, examples = [], []
    seen = set()
    for name in SIZES:
        candidates = bank(name, "dev")
        if name in SEEDS:
            generated = get(name).generate("train", SEEDS[name], per_family=12)
            if any(r["split"] != "train" or r["skill"] != name for r in generated):
                raise ValueError("Generator provenance mismatch")
            candidates.extend(generated)
        for row in candidates:
            key = canonical(prompt(row))
            if key in seen:
                continue
            example = verified(row)
            if example:
                rows.append(row)
                examples.append(example)
                seen.add(key)
    count = check_overlap(rows)
    data = "".join(json.dumps(x, ensure_ascii=False, allow_nan=False) + "\n" for x in examples).encode()
    print(Counter((x["skill"], x["source"]) for x in examples))
    print(f"train={len(examples)} frozen={count} overlap=0 sha256={digest(data)}")
    return data


def check_file(path, expected):
    if path.read_bytes() != expected:
        raise ValueError("Training file differs from verified rebuild")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", type=Path)
    group.add_argument("--check", type=Path)
    args = parser.parse_args()
    data = build()
    if args.write:
        with args.write.open("xb") as f:
            f.write(data)
    if args.check:
        check_file(args.check, data)
