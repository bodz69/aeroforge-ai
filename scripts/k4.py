"""K4 declared populations, admission audit, concurrent flights and scoring."""

import argparse
import json
import math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from random import Random
from statistics import fmean
from time import monotonic

from aeroforge.application.core_admission import RELEASE, ROOT, admit, proposal
from aeroforge.application.uav_admission import AdmissionRejected
from aeroforge.domain.core_release import check_release
from aeroforge.domain.uav import canonical_contract_json
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.skills.plan import generate
from aeroforge.verification.uav_verifier_v2 import verify

VEHICLES = ("quad_x_2kg", "hexa_x_8kg")


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


def latin(seed):
    rng = Random(seed)
    while True:
        columns = []
        for _ in range(16):
            bins = list(range(30))
            rng.shuffle(bins)
            columns.append([(i + rng.random()) / 30 for i in bins])
        yield from zip(*columns, strict=True)


def environment(seed, speed, theta):
    return dict(
        seed=seed,
        north_mps=speed * math.cos(theta),
        east_mps=speed * math.sin(theta),
        gust_sigma_mps=0.35,
        gust_tau_s=2,
    )


def envelope():
    for j, vehicle in enumerate(VEHICLES):
        accepted = 0
        for i, u in enumerate(latin(730201 + j)):
            points = [
                dict(north_m=400 * u[6 + 2 * k] - 200, east_m=400 * u[7 + 2 * k] - 200)
                for k in range(1 + int(5 * u[2]))
            ]
            mission = dict(
                takeoff_alt_m=2 + 28 * u[0],
                cruise_speed_mps=1 + 9 * u[1],
                home_tolerance_m=0.5 + 4.5 * u[3],
                waypoints=points,
            )
            env = environment(731000 + 10000 * j + i, 6 * u[4], math.tau * u[5])
            data = proposal(f"envelope-{vehicle}-{i:04}", mission, vehicle, env)
            try:
                admit(data)
            except AdmissionRejected as exc:
                yield data, exc.code.value
            else:
                yield data, None
                accepted += 1
            if accepted == 30:
                break


def regression():
    for vehicle in VEHICLES:
        for seed in range(20):
            env = environment(seed, 3, math.tau * Random(seed).random())
            mission = dict(
                takeoff_alt_m=8,
                cruise_speed_mps=3,
                home_tolerance_m=2,
                waypoints=[
                    dict(north_m=n, east_m=e) for n, e in [(20, 0), (20, 20), (0, 20)]
                ],
            )
            yield proposal(f"k2-{vehicle}-{seed:02}", mission, vehicle, env), None


def goals():
    seen = Counter()
    for row in generate("train", 730101, 4):
        family = row["family"]
        seen[family] += 1
        if seen[family] <= 2 or family == "unsafe":
            yield {k: row[k] for k in ("task_id", "family", "lang", "expect", "goal")}


def flight(case):
    root, data, limit = case
    run = data["experiment_id"]
    folder = root / run
    folder.mkdir()
    contract = folder / "contract.json"
    out = folder / "evidence"
    contract.write_bytes(canonical_contract_json(data))
    result = dict(run=run, verdict="NOT_VERIFIED")
    try:
        exp = admit(data)
        result.update(estimate=asdict(exp.estimate))
        CoreExecutor().execute(
            contract,
            out,
            run_id=run,
            token=1,
            deadline=monotonic() + 360,
            heartbeat=lambda: None,
            limit_s=limit,
        )
        checks = verify(out, contract)
        result.update(
            verdict=checks.verdict, failed=[c.name for c in checks.checks if not c.ok]
        )
        result.update(
            {
                c.name: float(c.detail)
                for c in checks.checks
                if c.name in ("max_route_distance_m", "max_ground_speed_mps")
            }
        )
        truth = json.loads((out / "ground_truth.json").read_bytes())
        t, wh = truth["elapsed_s"], truth["energy_wh"]
        result.update(
            seconds=t,
            wh=wh,
            error_s=exp.estimate.seconds - t,
            error_wh=exp.estimate.wh - wh,
        )
    except Exception as exc:
        result.update(verdict="NOT_VERIFIED", error=repr(exc))
    write(folder / "result.json", result)
    print(run, result["verdict"], result.get("failed", result.get("error")), flush=True)
    return result


def summarize(results):
    summary = dict(verdicts=dict(Counter(r["verdict"] for r in results)))
    for key, error in [("seconds", "error_s"), ("wh", "error_wh")]:
        measured = [r for r in results if r.get(key, 0) > 0]
        if measured:
            summary[key] = dict(
                n=len(measured),
                mean_error=fmean(r[error] for r in measured),
                mape_pct=100 * fmean(abs(r[error] / r[key]) for r in measured),
            )
    return summary


def ready():
    release = json.loads(RELEASE.read_bytes())
    check_release(release["id"], release["sha256"])
    fc = ROOT / "src/aeroforge/core/fc"
    if not all(
        (fc / name).is_file()
        for name in ("link_gate.py", "link.py", "link_decode.py", "link_action.py")
    ):
        raise RuntimeError("Missing AeroLink vehicle release")
    return release["sha256"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("matrix", choices=["envelope", "k2"])
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--admission-only", action="store_true")
    args = parser.parse_args()
    if not args.admission_only:
        ready()
    args.out.mkdir(parents=True)
    k2 = args.matrix == "k2"
    draws = list(regression() if k2 else envelope())
    write(args.out / "draws.json", draws)
    refused = Counter(r for _, r in draws if r)
    cases = [
        (args.out, data, 180 if k2 else 300) for data, reason in draws if not reason
    ]
    print(len(cases), "admitted", refused, flush=True)
    if args.admission_only:
        return
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(flight, cases))
    summary = dict(
        matrix=args.matrix,
        release=draws[0][0]["simulator"]["release_sha256"],
        refused=refused,
        results=results,
        **summarize(results),
    )
    write(args.out / "summary.json", summary)
    names = {r["run"] for r in results}
    if len(names) != (40 if k2 else 60) or summary["verdicts"] != {"PASS": len(names)}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
