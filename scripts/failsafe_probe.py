"""Offline falsification test for MU8d. Stop searching when a design achieves ten home landings."""

import math
import sys
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from itertools import product
from pathlib import Path
from unittest.mock import patch

from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.core import vehicle
from aeroforge.core.params import check, default_params
from aeroforge.core.sim6 import Sim, Wind
from aeroforge.core_runner_bench import QUAD
from aeroforge.core_runner_v3 import flight
from aeroforge.core_runner_v3.incidents import Incident
from aeroforge.core_runner_v3.recording import Recorder
from aeroforge.application.slice import canonical_json, sha256

KINDS = ("LINK_LOSS", "BATTERY_DROP", "GPS_LOSS", "GPS_GLITCH", "GUST")
SEEDS = (1, 2)
CASES = tuple(product(KINDS, SEEDS))


def mission(i):
    n = 19 + i % 4 * 2
    e = (1 if i % 2 else -1) * (7 + i % 5)
    route = [dict(north_m=n, east_m=0), dict(north_m=n, east_m=e)]
    if i % 2:
        route.append(dict(north_m=4, east_m=e))
    zones = [
        dict(north_m=n / 2, east_m=-math.copysign(5 + i % 4, e), radius_m=2),
        dict(north_m=5, east_m=e + math.copysign(6, e), radius_m=3),
        dict(north_m=-6, east_m=1, radius_m=3),
    ]
    if i % 2:
        # A diagonal shortcut across the rectangle can intersect this circle.
        zones[0] = dict(north_m=n / 2, east_m=e / 2, radius_m=1.25)
    inputs = dict(
        takeoff_alt_m=4 + i % 6,
        cruise_speed_mps=3 + i % 5,
        home_tolerance_m=2,
        waypoints=route,
    )
    env = dict(
        north_mps=i % 7 - 3,
        east_mps=i % 5 - 2,
        gust_sigma_mps=0.35,
        gust_tau_s=2,
        seed=100 + i,
    )
    data = proposal(
        f"probe-{i}",
        inputs,
        environment=env,
        zones=zones[: 1 + i % 3],
        start=40 + i * 5 % 61,
    )
    return data, dict(radius_m=32 + 3 * (i % 6), ceiling_m=14 + i % 8)


def designs():
    yield default_params()
    for action, delay, radius, ceiling, low in product(
        ("RTL", "LAND"), (0, 1), (30, 32), (12, 14), (25, 20)
    ):
        p = default_params()
        p.update(GF_RADIUS_M=radius, GF_CEILING_M=ceiling, BAT_LOW_PCT=low)
        for k in ("LINK", "BAT", "GPS", "NAV", "FENCE"):
            p[f"FS_{k}_ACTION"] = action
            p[f"FS_{k}_DELAY_S"] = delay
        yield p


def run(job):
    data, site, p, kind, seed = job
    # Gust is injected only into sim6, outside the admitted v3 incident enum.
    choice = dict(kind=kind, seed=seed)
    exp = admit(dict(data, incident=None if kind == "GUST" else choice))
    log = Recorder(Path("."), exp, 0)
    log.files = {k + ".jsonl": BytesIO() for k in ("aerolink", "telemetry", "events")}
    fault = Incident(data["inputs"], choice, data["zones"])
    if kind == "GUST":
        fault.fraction = (0.31, 0.40)[seed - 1]

    class TestSim(Sim):
        def step(self, cmd):
            if kind == "GUST" and fault.record:
                elapsed = self.truth.t - fault.record["second"]
                if elapsed < 2.2:
                    self.wind = Wind((31.0, 0.0, 0.0), 2, 0.35)
                else:
                    env = data["environment"]
                    self.wind = Wind((env["north_mps"], env["east_mps"], 0.0), 2, 0.35)
            return super().step(cmd)

    # Each worker owns its runner imports. The v3 release and flight code stay pinned.
    with (
        patch.object(flight, "default_params", lambda: p),
        patch.object(flight, "Sim", TestSim),
        patch.object(flight, "Incident", lambda *_: fault),
    ):
        try:
            flight.fly(exp, log, exp.max_duration_s, lambda: False)
        except TimeoutError:
            return -1
    if not fault.record or not log.horizontal[-1][5]:
        return -1
    peak = 0
    for n, e, _, _, alt, *_ in log.horizontal:
        peak = max(peak, math.hypot(n, e))
        if alt > site["ceiling_m"] or any(
            math.hypot(n - z["north_m"], e - z["east_m"]) < z["radius_m"]
            for z in data["zones"]
        ):
            return -1
    if kind == "GUST" and peak <= p["GF_RADIUS_M"]:
        return -2
    return int(math.hypot(n, e) <= data["inputs"]["home_tolerance_m"])


def probe(count):
    quad = vehicle.load(QUAD)
    cache = {}
    best = {}
    with ProcessPoolExecutor(8) as pool:
        for j, p in enumerate(designs()):
            jobs = {}
            for i in range(count):
                if best.get(i) == 10:
                    continue
                data, site = mission(i)
                admit(data)
                if not check(p, quad, site):
                    jobs[i] = (data, site, p)
            if not jobs:
                print(j, "no eligible remaining missions", flush=True)
                continue
            keys = {i: sha256(canonical_json(args)) for i, args in jobs.items()}
            missing = {
                keys[i]: args for i, args in jobs.items() if keys[i] not in cache
            }
            tasks = [(*args, *c) for args in missing.values() for c in CASES]
            results = iter(pool.map(run, tasks))
            for key in missing:
                cache[key] = [next(results) for _ in CASES]
            for i, key in keys.items():
                values = cache[key]
                if min(values) >= 0:
                    best[i] = max(best.get(i, 0), sum(values))
                print(j, i, *values, flush=True)
            if len(best) == count and min(best.values()) == 10:
                break
    print(
        "solved",
        len(best),
        "all home",
        sum(v == 10 for v in best.values()),
        "of",
        count,
    )


if __name__ == "__main__":
    probe(int(sys.argv[1]) if len(sys.argv) > 1 else 12)
