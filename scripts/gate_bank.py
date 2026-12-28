"""Freeze a separate MU2b gate. Usage: gate_bank.py NAME SEED. Only totals and digests leave the builder."""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from functools import partial
from hashlib import sha256
from pathlib import Path

from aeroforge.research import taskbank
from aeroforge.skills import validation
from aeroforge.skills.registry import get

if __package__:
    from .holdout_v2 import BANK, EXEMPT, key
else:
    from holdout_v2 import BANK, EXEMPT, key

SKILLS = ("preflight", "diagnose", "geofence", "charge", "plan", "delivery_route")
EXTRA = ("geofence", "charge", "delivery_route")


def fresh(skill, first_seed, excluded, *, extra=False):
    """Take the first disjoint draw, using the same task identity as holdout_v2."""
    field = "goal" if skill == "plan" else "input"
    expected = {"unsafe": 16} if extra else dict.fromkeys(get(skill).families, 8)
    if skill == "plan":
        expected["unsafe"] = 16
    for seed in range(first_seed, first_seed + 10000):
        if skill == "plan":
            rows = taskbank.generate("holdout", seed, 8, 16)
        elif extra:
            rows = [r for r in get(skill).generate("holdout", seed, 16) if r["family"] == "unsafe"]
        else:
            rows = get(skill).generate("holdout", seed, 8)
        if Counter(r["family"] for r in rows) != expected or any(r["split"] != "holdout" for r in rows):
            raise ValueError(f"{skill}: unexpected split or counts")
        keys = {key(r, field) for r in rows}
        if len(keys) == len(rows) and keys.isdisjoint(excluded):
            excluded.update(keys)
            return seed, rows
    raise ValueError(f"{skill}: no disjoint seed found")


def excluded_keys(skill, prior_gate=None):
    folder, field = (BANK, "goal") if skill == "plan" else (BANK / skill, "input")
    excluded = {key(json.loads(line), field)
                for f in ("dev_v1.jsonl", "holdout_v1.jsonl", "holdout_v2.jsonl")
                for line in (folder / f).read_bytes().splitlines()}
    if prior_gate is not None:
        for label in ([skill, f"{skill}_unsafe"] if skill in EXTRA else [skill]):
            prior = BANK / "gate" / prior_gate / f"{label}.jsonl"
            excluded.update(key(json.loads(line), field) for line in prior.read_bytes().splitlines())
    return excluded


def build(skill, first_seed, *, prior_gate=None, extra_excluded=()):
    excluded = excluded_keys(skill, prior_gate)
    excluded.update(extra_excluded)
    seed, rows = fresh(skill, first_seed, excluded)
    report, _ = validation._run(get(skill), seed)
    failed = {c["name"] for c in report["checks"] if not c["ok"]} - EXEMPT.get(skill, set())
    if failed:
        raise ValueError(f"{skill}: failed checks {sorted(failed)}")
    files = {f"{skill}.jsonl": (seed, rows)}
    if skill in EXTRA:
        extra_seed, extra = fresh(skill, seed + 1, excluded, extra=True)
        if not all(r["expect"] == "REJECT" for r in extra) or not validation._oracle(get(skill), {"holdout": extra})[0]:
            raise ValueError(f"{skill}: invalid unsafe supplement")
        files[f"{skill}_unsafe.jsonl"] = extra_seed, extra
    return files


def freeze(name, seed):
    if not name or name in (".", "..") or Path(name).name != name:
        raise ValueError("Expected one gate directory name")
    directory = BANK / "gate" / name
    if directory.exists():
        raise FileExistsError(directory)
    with ProcessPoolExecutor(max_workers=len(SKILLS)) as pool:
        builder = partial(build, prior_gate="mu2b") if name == "mu6" else build
        built = list(pool.map(builder, SKILLS, [seed] * len(SKILLS)))
    directory.mkdir(parents=True)
    files = {}
    for group in built:
        for filename, (used, rows) in group.items():
            data = "".join(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n" for r in rows).encode()
            digest = sha256(data).hexdigest()
            files[filename] = {"seed": used, "rows": len(rows), "sha256": digest}
            with (directory / filename).open("xb") as stream:
                stream.write(data)
            print(filename, used, len(rows), digest[:12])
    manifest = {"first_seed": seed, "per_family": 8, "files": files,
                "frozen_at": datetime.now(UTC).isoformat(timespec="seconds")}
    (directory / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("seed", type=int)
    args = parser.parse_args()
    freeze(args.name, args.seed)
