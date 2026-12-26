"""Freeze the second UAV holdout: the existing generators with an unused seed. Prints totals only, never rows."""

import json
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from aeroforge.research import taskbank
from aeroforge.skills import validation
from aeroforge.skills.registry import get

BANK = Path(__file__).resolve().parents[1] / "evals/uav"
SEED = 20261226
# Plan predates the gate: it doubles the unsafe family and reuses short goals across train and dev, so its v1 bank fails
# these two checks as well. Overlap of the holdout with dev is checked below for every skill.
EXEMPT = {"plan": {"separation", "balance"}}
SKILLS = ("plan", "preflight", "calc", "geofence", "diagnose", "charge", "delivery_route")


def key(row, field):
    return json.dumps(row.get(field), sort_keys=True, ensure_ascii=False)


def build(name):
    """Return the bank from the first seed at or after SEED that repeats no v1 task, with its gate results.

    The structured input is the content of a task. A goal then only names two or three of its numbers, so it may recur."""
    folder, field = (BANK, "goal") if name == "plan" else (BANK / name, "input")
    old = {key(json.loads(line), field)
           for f in ("dev_v1.jsonl", "holdout_v1.jsonl") for line in (folder / f).read_bytes().splitlines()}
    seed = SEED
    while True:
        rows = taskbank.generate("holdout", seed, 8, 16) if name == "plan" else get(name).generate("holdout", seed)
        if not old & {key(r, field) for r in rows}:
            break
        seed += 1
    report, _ = validation._run(get(name), seed)
    data = "".join(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n" for r in rows).encode()
    return name, seed, folder / "holdout_v2.jsonl", data, len(rows), {c["name"]: c["ok"] for c in report["checks"]}


def main():
    with ProcessPoolExecutor() as pool:
        built = list(pool.map(build, SKILLS))
    files = {}
    for name, seed, path, data, count, gate in built:
        print(name, seed, count, sha256(data).hexdigest()[:12], gate)
        if not all(ok for check, ok in gate.items() if check not in EXEMPT.get(name, ())):
            raise SystemExit(f"{name}: gate failed, nothing written")
        files[path.relative_to(BANK).as_posix()] = {"seed": seed, "rows": count, "sha256": sha256(data).hexdigest()}
    for _, _, path, data, _, _ in built:
        with path.open("xb") as stream:
            stream.write(data)
    manifest = {"first_seed": SEED, "per_family": 8, "files": files, "frozen_at": datetime.now(UTC).isoformat(timespec="seconds")}
    (BANK / "HOLDOUT_V2.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
