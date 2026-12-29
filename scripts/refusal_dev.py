"""Rebuild the MU13 development sets offline. Print only counts and digests."""

import json
import sys
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path

if not __package__:
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "src"), str(root)]

from aeroforge.application.slice import canonical_json
from aeroforge.skills import refusals
from scripts import refusal_gate

BANK = refusal_gate.BANK.parents[1] / "dev" / "mu13"
SEED = 763400
PARTS = ("tune", "check")


def sentence(text):
    words = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    return "".join(c for c in words if c.isalnum())


def prior_keys(root):
    """Read other banks only for overlap detection. Never log their contents."""
    goals, inputs = set(), set()
    for path in root.rglob("*.jsonl"):
        if path.parent == BANK:
            continue
        with path.open("rb") as stream:
            for line in stream:
                row = json.loads(line)
                goals.add(sentence(row["goal"]))
                if "input" in row:
                    inputs.add(refusal_gate.gate_bank.key(row, "input"))
    for path in root.rglob("phrases.json"):
        if path.parent != BANK:
            for languages in json.loads(path.read_bytes()).values():
                for pairs in languages.values():
                    for pair in pairs:
                        goals.update(sentence(pair[label]) for label in ("reject", "twin"))
    for skill in refusal_gate.SKILLS:
        for pair in refusals.phrases(skill, "train"):
            goals.update(sentence(pair[label]) for label in ("reject", "twin"))
    return goals, inputs


def pools(skill, source):
    if set(source[skill]) != {"vi", "en"}:
        raise ValueError("Invalid languages")
    groups = {}
    for part in PARTS:
        subset = {lang: [p for p in items if p["part"] == part]
                  for lang, items in source[skill].items()}
        groups[part] = refusal_gate.phrases(skill, {skill: subset})
    if sum(map(len, source[skill].values())) != 80:
        raise ValueError("Invalid part counts")
    return groups


def build(skill, source, goals, inputs):
    groups = pools(skill, source)
    pool = [pair for pairs in groups.values() for pair in pairs]
    parts = {}
    for part, pairs in groups.items():
        for pair in pairs:
            for label in ("reject", "twin"):
                text = pair[label]
                key = sentence(text)
                if not 5 <= len(text.split()) <= 45 or not key or key in goals:
                    raise ValueError("Invalid or repeated sentence")
                goals.add(key)
                parts[text] = part

    rows = refusals.generate(skill, SEED, "train", pairs=pool)
    keys = Counter(refusal_gate.gate_bank.key(row, "input") for row in rows)
    if len(keys) != len(pool) or set(keys.values()) != {2} or not inputs.isdisjoint(keys):
        raise ValueError("Repeated physical input")
    inputs.update(keys)
    return {part: [row for row in rows if parts[row["goal"]] == part] for part in PARTS}


def freeze(directory=BANK):
    source = (directory / "phrases.json").read_bytes()
    phrases = json.loads(source)
    if set(phrases) != set(refusal_gate.SKILLS):
        raise ValueError("Invalid skills")
    goals, inputs = prior_keys(refusal_gate.gate_bank.BANK)
    files, outputs = {}, {}
    for skill in refusal_gate.SKILLS:
        for part, rows in build(skill, phrases, goals, inputs).items():
            name = f"{skill}_{part}.jsonl"
            if Counter(row["expect"] for row in rows) != {"ANSWER": 40, "REJECT": 40}:
                raise ValueError("Invalid development counts")
            data = b"".join(canonical_json(row) + b"\n" for row in rows)
            files[name] = dict(pairs=40, rows=len(rows), sha256=sha256(data).hexdigest())
            outputs[name] = data
    manifest = dict(seed=SEED, split="train", phrases_sha256=sha256(source).hexdigest(), files=files)
    outputs["MANIFEST"] = canonical_json(manifest) + b"\n"
    if any((directory / name).exists() for name in outputs):
        raise FileExistsError("MU13 output exists")
    for name, data in outputs.items():
        with (directory / name).open("xb") as stream:
            stream.write(data)
    for name, info in files.items():
        print(name, info["rows"], info["sha256"])


if __name__ == "__main__":
    freeze()
