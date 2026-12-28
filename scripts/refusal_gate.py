"""Freeze the offline MU12 gate from its own bilingual phrase source."""

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

if not __package__:
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "src"), str(root)]

from aeroforge.application.slice import canonical_json
from aeroforge.skills import refusals, registry
from scripts import gate_bank

SKILLS = ("charge", "delivery_route")
BANK = gate_bank.BANK / "gate" / "mu12"


def phrases(skill, source):
    pool = []
    families = set(registry.get(skill).families) - {"unsafe"}
    for lang in ("vi", "en"):
        items = source[skill][lang]
        if len(items) != 20 or any(p["family"] not in families for p in items):
            raise ValueError("Invalid MU12 family or language counts")
        pool.extend(dict(p, lang=lang) for p in items)
    if Counter(p["way"] for p in pool) != dict.fromkeys(refusals.WAYS, 5):
        raise ValueError("Invalid MU12 way counts")
    return pool


def other_keys(skill):
    """Compare structured inputs only. Later banks need not exist in every checkout."""
    root = gate_bank.BANK
    paths = [root / "gate" / "mu6" / f"{skill}{suffix}.jsonl" for suffix in ("", "_unsafe")]
    paths.extend(root / kind / "master" / f"{skill}.jsonl" for kind in ("everyday", "refusals"))
    return {gate_bank.key(json.loads(line), "input")
            for path in paths if path.is_file() for line in path.read_bytes().splitlines()}


def build(skill, seed, pool):
    extra = other_keys(skill)
    ordinary = gate_bank.build(skill, seed, prior_gate="mu2b", extra_excluded=extra)
    excluded = gate_bank.excluded_keys(skill, "mu2b") | extra
    for _, rows in ordinary.values():
        excluded.update(gate_bank.key(row, "input") for row in rows)
    for used in range(seed, seed + 10000):
        rows = refusals.generate(skill, used, "holdout", pairs=pool)
        keys = {gate_bank.key(row, "input") for row in rows}
        if len(keys) == len(pool) and keys.isdisjoint(excluded):
            return {**ordinary, f"{skill}_pairs.jsonl": (used, rows)}
    raise ValueError("No disjoint pair draw")


def freeze(seed, directory=BANK):
    target = directory / "MANIFEST"
    if target.exists():
        raise FileExistsError(target)
    source = (directory / "phrases.json").read_bytes()
    phrases_by_skill = json.loads(source)
    files = {}
    manifest = dict(first_seed=seed, split="holdout", per_family=8,
                    phrases_sha256=sha256(source).hexdigest(), files=files)
    outputs = {}
    for skill in SKILLS:
        pool = phrases(skill, phrases_by_skill)
        for name, (used, rows) in build(skill, seed, pool).items():
            data = b"".join(canonical_json(row) + b"\n" for row in rows)
            outputs[name] = data
            files[name] = dict(seed=used, rows=len(rows), sha256=sha256(data).hexdigest())
    if any((directory / name).exists() for name in outputs):
        raise FileExistsError("MU12 output exists")
    outputs[target.name] = canonical_json(manifest) + b"\n"
    for name, data in outputs.items():
        with (directory / name).open("xb") as stream:
            stream.write(data)
    for name, info in files.items():
        print(name, info["rows"], info["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["freeze"])
    parser.add_argument("seed", type=int)
    freeze(parser.parse_args().seed)
