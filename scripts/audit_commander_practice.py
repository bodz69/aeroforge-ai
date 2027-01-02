"""Offline MU19 audit. Run with PYTHONPATH=src python -m scripts.audit_commander_practice PILOTS."""

import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.application import commander_rules as rules
from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.application.model_schema import validate
from aeroforge.core_runner_v3.flight import fly
from aeroforge.core_runner_v3.recording import Recorder
from aeroforge.domain.core_release import digest
from scripts import build_commander_roles as roles, work_sheets
from scripts.commander import diagnosis


def incident(directory, record, row):
    """Some train archives kept only the digest. Replay just through the injection."""
    path = directory / record["evidence_dir"] / "incident.json"
    if path.exists():
        raw = path.read_bytes()
    elif not row["incident"]:
        raw = b"{}"
    else:
        experiment = admit(proposal(record["id"][:32], record["mission"], environment=row["environment"],
                                    zones=record["site"]["zones"], start=record["site"]["battery_pct"],
                                    incident=row["incident"]))
        with TemporaryDirectory() as tmp:
            log = Recorder(Path(tmp) / "flight", experiment, 1)

            def recorded():
                # GPS_GLITCH also records the first affected fix, after the trigger.
                return bool(log.incident) and (log.incident["kind"] != "GPS_GLITCH" or "fix_s" in log.incident)

            try:
                with log:
                    fly(experiment, log, 360, recorded)
            except InterruptedError:
                if not recorded():
                    raise
            raw = (log.out / "incident.json").read_bytes()
    if digest(raw) != record["hashes"]["incident.json"]:
        raise ValueError(f"Unverified incident at {directory}")
    return json.loads(raw)


def audit(job):
    directory, row = job
    record = json.loads((directory / "record.json").read_bytes())
    counts = Counter()
    if stage := record["stages"].get("flight_review"):
        tables = stage["request"]["input"].copy()
        table = tables["vehicle_log.csv"]
        tables["windows"] = rules.review_windows(table)
        end = int(float(table.splitlines()[-1].partition(",")[0]))
        if end > 10 and end % 10 in (1, 2):
            counts[f"tail_{end % 10}"] += 1
        answer = work_sheets.flight_review(tables)
        validate(answer, roles.REVIEW)
        if rules.review_violations(answer, dict(input=tables)):
            raise ValueError(f"Invalid worksheet at {directory}")
        counts["logs"] += 1
        counts["right"] += diagnosis(answer, incident(directory, record, row))
    if stage := record["stages"].get("reroute"):
        counts["reroute_requests"] += 1
        for key in ("first", "second", "repair", "second_repair"):
            answer = stage.get(key, {}).get("answer")
            if not answer:
                continue
            request = stage["request"]
            rejected = bool(rules._route_violations(answer, request))
            issues = rules.reroute_violations(answer, request)
            if rejected != bool(issues):
                raise ValueError(f"Changed admission at {directory}")
            category = answer["command"] + ("_rejected" if rejected else "_permitted")
            counts[category] += 1
            if any(issue.startswith("Bend for ") for issue in issues):
                counts[category + "_explained"] += 1
                counts["explained_" + key] += 1
    return counts


def main(root):
    total = Counter()
    with ProcessPoolExecutor(7) as pool:
        for seed in range(763301, 763313):
            folder = root / f"mu7-{seed}"
            protocol = json.loads((folder / "run/protocol.json").read_bytes())
            if protocol["split"] != "train":
                raise ValueError("Only train practice archives are supported")
            raw = (folder / "bank.jsonl").read_bytes()
            if digest(raw) != protocol["bank_sha256"]:
                raise ValueError("Changed practice inputs")
            rows = [json.loads(line) for line in raw.splitlines()]
            if len(rows) != 50 or any(row["split"] != "train" for row in rows):
                raise ValueError("Expected one complete train set")
            jobs = ((folder / f"run/{i:03}", row) for i, row in enumerate(rows))
            counts = Counter()
            for result in pool.map(audit, jobs):
                counts.update(result)
            print(seed, dict(counts), flush=True)
            total.update(counts)
    print("total", dict(total))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
