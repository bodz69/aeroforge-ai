"""Rebuild the MU13 or MU14 development sets offline. Print only counts and digests."""

import argparse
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
SEEDS = {"mu13": 763400, "mu14": 763500}
PAIR_COUNTS = {"mu13": {"tune": 40, "check": 40}, "mu14": {"tune": 80, "check": 40}}
PARTS = ("tune", "check")


def sentence(text):
    words = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    return "".join(c for c in words if c.isalnum())


def prior_keys(root, bank="mu13"):
    """Read other banks only for overlap detection. Never log their contents."""
    current = BANK.with_name(bank)
    goals, inputs = set(), set()
    for path in root.rglob("*.jsonl"):
        if path.parent == current:
            continue
        with path.open("rb") as stream:
            for line in stream:
                row = json.loads(line)
                goals.add(sentence(row["goal"]))
                if "input" in row:
                    inputs.add(refusal_gate.gate_bank.key(row, "input"))
    for path in root.rglob("phrases.json"):
        if path.parent != current:
            for languages in json.loads(path.read_bytes()).values():
                for pairs in languages.values():
                    for pair in pairs:
                        goals.update(sentence(pair[label]) for label in ("reject", "twin"))
    for skill in refusal_gate.SKILLS:
        for pair in refusals.phrases(skill, "train"):
            goals.update(sentence(pair[label]) for label in ("reject", "twin"))
    return goals, inputs


def pools(skill, source, bank="mu13"):
    if set(source[skill]) != {"vi", "en"}:
        raise ValueError("Invalid languages")
    counts = PAIR_COUNTS[bank]
    groups = {}
    for part, count in counts.items():
        subset = {lang: [p for p in items if p["part"] == part]
                  for lang, items in source[skill].items()}
        if any(len(items) != count // 2 for items in subset.values()):
            raise ValueError("Invalid language or part counts")
        # The shared validator takes 20 pairs per language at a time.
        groups[part] = []
        for start in range(0, count // 2, 20):
            block = {lang: items[start:start + 20] for lang, items in subset.items()}
            groups[part].extend(refusal_gate.phrases(skill, {skill: block}))
    if sum(map(len, source[skill].values())) != sum(counts.values()):
        raise ValueError("Invalid part counts")
    return groups


def build(skill, source, goals, inputs, bank="mu13"):
    groups = pools(skill, source, bank)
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

    rows = refusals.generate(skill, SEEDS[bank], "train", pairs=pool)
    keys = Counter(refusal_gate.gate_bank.key(row, "input") for row in rows)
    if len(keys) != len(pool) or set(keys.values()) != {2} or not inputs.isdisjoint(keys):
        raise ValueError("Repeated physical input")
    inputs.update(keys)
    return {part: [row for row in rows if parts[row["goal"]] == part] for part in PARTS}


def freeze(directory=None, *, bank="mu13"):
    if directory is None:
        directory = BANK.with_name(bank)
    source = (directory / "phrases.json").read_bytes()
    phrases = json.loads(source)
    if set(phrases) != set(refusal_gate.SKILLS):
        raise ValueError("Invalid skills")
    goals, inputs = prior_keys(refusal_gate.gate_bank.BANK, bank)
    files, outputs = {}, {}
    for skill in refusal_gate.SKILLS:
        for part, rows in build(skill, phrases, goals, inputs, bank).items():
            count = PAIR_COUNTS[bank][part]
            name = f"{skill}_{part}.jsonl"
            if Counter(row["expect"] for row in rows) != {"ANSWER": count, "REJECT": count}:
                raise ValueError("Invalid development counts")
            data = b"".join(canonical_json(row) + b"\n" for row in rows)
            files[name] = dict(pairs=count, rows=len(rows), sha256=sha256(data).hexdigest())
            outputs[name] = data
    manifest = dict(seed=SEEDS[bank], split="train", phrases_sha256=sha256(source).hexdigest(), files=files)
    outputs["MANIFEST"] = canonical_json(manifest) + b"\n"
    if any((directory / name).exists() for name in outputs):
        raise FileExistsError("Development output exists")
    for name, data in outputs.items():
        with (directory / name).open("xb") as stream:
            stream.write(data)
    for name, info in files.items():
        print(name, info["rows"], info["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", choices=SEEDS, nargs="?", default="mu13")
    freeze(bank=parser.parse_args().bank)
