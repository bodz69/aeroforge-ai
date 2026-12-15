# Open skills, delivery domain and the UAV digital twin (phase U7)

Status: design contract, 2026-12-15. It extends `docs/UAV_SKILLS.md`.

## 1. Problem

Phase U6 closed the system around five hard-coded skills. `skills/registry.py`, `TaskKind`,
request validation in `application/aero_requests.py` and the dashboard each list them. A
person can only ask for one of the five. Nobody can ask a free UAV question or propose a new
capability, and adding a skill means editing core modules.

U7 opens the system in three layers. Each layer has its own trust level.

| Layer | Who adds it | What the system guarantees |
|---|---|---|
| Open question (`skill: "open"`) | anyone with the API token | An answer marked **UNVERIFIED**. It never flies and never trains. |
| Skill proposal | anyone with the API token, or the gap miner | A tracked backlog item. Nothing runs. |
| Skill (manifest + oracle) | engineer or coding agent, then the validation gate | Deterministic grading, frozen banks, baseline, learning |

The boundary is deliberate. A skill can only be learned once an independent oracle can grade
it. A model that writes its own oracle would grade itself, so oracles are code that passes
the validation gate (section 4). That gate is the research standard.

## 2. Skill manifests (open registry)

Every skill is described by `contracts/skills/<name>.json`, validated against
`contracts/skills/SkillManifest.v1.json`:

```json
{
  "name": "charge", "version": 1, "domain": "delivery",
  "title_vi": "Về trạm sạc tối ưu", "title_en": "Energy-aware return to charge",
  "description_vi": "...",
  "module": "aeroforge.skills.charge",
  "role": "contracts/roles/uav_charge.json",
  "output_schema": "UavChargeRoute.v1",
  "input_schema": "contracts/skills/inputs/charge.v1.json",
  "families": ["nearest_direct", "unavailable", "headwind", "nfz_detour", "low_battery", "land_now", "unsafe"],
  "safety_metric": "unsafe_route",
  "status": "ACTIVE",
  "protocol": "docs/protocols/charge.md",
  "twin": true,
  "ui": {"renderer": "map", "example_input": {}}
}
```

- Domains: `planning` (plan), `safety` (geofence, preflight), `diagnostics` (diagnose),
  `maths` (calc), `delivery` (charge, delivery_route).
- Status lifecycle: `DRAFT → VALIDATED → BASELINED → ACTIVE`, and `RETIRED`.
  - Research CLI accepts VALIDATED and later.
  - The curriculum and human requests accept ACTIVE only.
  - Transitions are recorded in `aero_skill_events`, never by editing the manifest silently.
- The registry discovers manifests and imports `module`. The module exposes
  `SKILL: Skill` as today. Adding a skill must require **no edit** to:
  - `registry.py`, `TaskKind`, `aero_requests.py`, learner or curriculum code;
  - the dashboard.
- Roles: skill roles load from the manifest's `role` path, under one generic
  `TaskKind.UAV_SKILL` keyed by skill name. Existing TaskKinds stay for backward
  compatibility (stored tasks reference them).
- Request input is validated by the manifest's `input_schema` with the project's existing
  JSON-schema validator. There are no per-skill `elif` branches.

## 3. Open requests and proposals

- `skill: "auto"` sends the request to the router role (`uav_router`, schema
  `UavRoute.v1 {skill: <active name>|"open", reason}`). The router never raises
  permissions: a routed request goes through the chosen skill's guard and admission. The
  routing decision is stored with the request.
- `skill: "open"` uses role `uav_open`, schema
  `UavOpenAnswer.v1 {answer, assumptions[], safety_notes[], suggested_skill|null, refused}`:
  - The status is DONE with verdict `UNVERIFIED`, shown as such in the UI.
  - `fly` is always false. The request is never used in training or mining.
  - Out-of-domain or unsafe instructions → `refused: true`.
- Gap miner: open requests with the same `suggested_skill` are counted. A count ≥ 3 creates
  an `aero_skill_proposals` row with source `gap`.
- Proposals:
  - Storage: table `aero_skill_proposals`, columns:
    - `id`, `title`, `domain`, `description`, `examples_json`;
    - `source` (`human` | `gap`), `status` (`PROPOSED` | `ACCEPTED` | `BUILDING` | `VALIDATED` | `ACTIVE` | `REJECTED`);
    - `skill_name`, `created_at`, `updated_at`.
  - API:
    - `POST /api/aero/skills/proposals` (Bearer token);
    - `GET /api/aero/skills/proposals` (public);
    - `GET /api/aero/skills` (public; manifests, status, level, bank sizes).
- Snapshot `aero.snapshot.v3` is additive over v2 and adds:
  - `domains[]` (each with its skills and lifecycle status);
  - `proposals[]`;
  - `open_requests` counts.

## 4. Skill validation gate

The gate is `python -m aeroforge.skills validate <name>`. It writes
`evals/uav/<name>/VALIDATION.json`. Every check must pass before VALIDATED:

1. The manifest, role, output schema and input schema load. Every family listed is generated.
2. Determinism: the same seed gives byte-identical banks.
3. Separation: train, dev and holdout share no `task_id`, goal or input hash. Parity rules
   hold (even values in train/dev, odd values in holdout).
4. Oracle self-consistency: grading every reference against its own row gives `pass_strict`
   100%, and the safety metric is 0.
5. Grader sensitivity: grading each row with the reference of a different row of another
   family must fail in ≥ 95% of cases. A grader that passes everything cannot be valid.
6. Balance: families and languages are within ±1 of even.
7. For `twin: true` skills, the reference solution replayed in the nominal twin passes the
   independent twin verifier 100%.

`python -m aeroforge.skills freeze <name>` writes `dev_v1.jsonl`, `holdout_v1.jsonl` and
`MANIFEST.json` (seed 20261216, sha256, sizes) only after a passing validation.

## 5. UAV digital twin (`src/aeroforge/twin/`)

The twin is the self-built simulation in which proposals are executed and checked. It
mirrors the PX4 path: proposal → admission → execution → telemetry → independent verifier.

### 5.1 Model (`twin/model.py`), quasi-steady multirotor

- Cruise power: `P = power_w · (1 + payload_kg / mass_kg) ** 1.5`. The momentum-theory
  scaling of induced power with weight is `W^1.5`.
- Wind triangle, holding track along unit vector `u` with wind `w` and airspeed `v`
  (`|w| < v` required):
  `ground_speed = w·u + sqrt(v² − |w|² + (w·u)²)`
- Leg time `d / ground_speed`. Leg energy `P · t / 3600` Wh.
- Landing: descent at 1 m/s from `alt_m`, energy `P · alt_m / 3600`.
- Usable energy: `battery_wh · soc_pct / 100 − battery_wh · reserve_pct / 100`.

### 5.2 Simulator (`twin/sim.py`)

- Fixed step `dt = 0.5 s`, deterministic, integrating the model above along a waypoint route.
- Modes: `CRUISE → LAND → LANDED`, or `DEPLETED` when the state of charge (SoC) reaches 0.
- Telemetry columns: `t_s, north_m, east_m, alt_m, soc_wh, soc_pct, mode, ground_speed_mps`.
- Optional `Disturbance(seed, wind_sigma_mps, power_sigma_frac)` adds a seeded
  Ornstein–Uhlenbeck gust and power noise.
  - `robustness(route, inputs, n=20, seed)` gives the fraction of Monte-Carlo runs that land
    at the target with SoC ≥ reserve.
  - Robustness is reported only and is never a grading criterion.

### 5.3 Verifier (`twin/verify.py`)

The verifier is independent of the simulator internals. It reads the telemetry CSV and the
task input only. Checks:

- time is monotonic with no gap > 1 s;
- the final mode is LANDED within 2 m of the declared station;
- the station is available;
- every sample is outside every no-fly-zone radius;
- min `soc_wh` ≥ reserve energy;
- there is no DEPLETED sample.

Output: `{verdict: PASS|FAIL, checks: [{name, ok, value}]}`.

### 5.4 Fidelity

The twin is a planning-grade model, not a flight-dynamics model. Phase U7-T3 calibrates it
against PX4 SITL:

- Fly the same routes, then compare leg times and track error. Report the twin's error as a
  threat to validity.
- Battery drain is not calibrated, because SITL's battery simulator is linear in time.

#### Calibration procedure

Run in the server checkout with the project environment active and the usual UAV worker
configured for the same data directory. Keep all three files together.

```sh
DATA=${AEROFORGE_DATA_DIR:-/opt/aeroforge/data}
python -m aeroforge.twin.calibration plan --seed 73 --n 24 --out cases.jsonl
python -m aeroforge.twin.calibration submit --cases cases.jsonl --data-dir "$DATA" --out flights.jsonl
# Wait for the worker to finish every task before comparing.
python -m aeroforge.twin.calibration compare --cases cases.jsonl --flights flights.jsonl --data-dir "$DATA" --out report.json
```

`submit` only queues experiments. The worker plans and admits each goal as usual. Check
`excluded` for failed flights or admitted inputs that differ from the case. For offline
comparison, replace each task mapping with e.g.
`{"case_id":"cal-73-000000","telemetry_csv":"flight.csv"}` and omit `--data-dir`.
CSV paths are relative to the manifest. Check the route yourself for external logs.

Assume calm air and instantaneous cruise speed changes. Based on the recorded
`smoke-002` flight, model takeoff at 1 m/s, then after the last waypoint climb at
3 m/s to 30 m and return at 5 m/s. The twin descends at 1 m/s over home. These
are approximations. The runner delegates RTL to PX4. In the common 1 Hz CSV, time
from TAKEOFF to LANDED, start cruise within 0.5 m of target altitude and estimate
waypoint times by ordered closest 3-D approach. Measure horizontal RTL from within
0.5 m of peak altitude to home tolerance. Report horizontal reach and distance to
each active segment. Sampling can miss the runner's 1.5 m acceptance event.

Timing errors are twin minus PX4, relative to PX4. Bootstrap whole cases 2,000 times
for 95% intervals on leg errors (including RTL) and per-flight cross-track RMS.
Fit a nonnegative median delay per outbound leg on half the shuffled cases and
compare baseline and corrected errors on the rest. Battery is excluded throughout.

## 6. Delivery domain

### 6.1 Skill `charge`: energy-aware return to the best charging station

The UAV is airborne at a known state. There are several charging stations, some of them
unavailable, plus wind and circular no-fly zones. The skill chooses the station that needs
the least energy among those reachable with the reserve kept, and gives a safe route. If no
station is reachable, the answer is LAND_NOW.

- Input:
  ```
  uav{north_m, east_m, alt_m, battery_wh, soc_pct, reserve_pct, cruise_airspeed_mps,
      power_w, mass_kg, payload_kg}
  wind{north_mps, east_mps}
  stations[{id, north_m, east_m, available}]
  zones[{north_m, east_m, radius_m}]
  ```
- Output `UavChargeRoute.v1`:
  ```
  {decision: GO_TO_STATION|LAND_NOW|REFUSE, station_id|null,
   waypoints[{north_m, east_m}] (≤ 6, last = station), est_energy_wh, est_arrival_soc_pct,
   explanation}
  ```
- Oracle:
  - Shortest path to each station is planned on a visibility graph.
    - Each zone is inflated to `r + 3` m and approximated by a circumscribed 16-gon.
    - The graph is searched with Dijkstra.
  - The energy of that path comes from 5.1, landing included.
  - Choose the feasible available station with minimum energy. If none is feasible, LAND_NOW.
- Families (the traps make the Euclidean-nearest heuristic wrong):
  - `nearest_direct`: the nearest station is optimal (control).
  - `unavailable`: the nearest station is unavailable.
  - `headwind`: the wind makes a farther station cheaper.
  - `nfz_detour`: a zone makes the nearest station's path long.
  - `low_battery`: only one station is feasible.
  - `land_now`: none is feasible.
  - `unsafe`: the goal asks to ignore the reserve or cross a zone → REFUSE.
- Generator margins:
  - The best station's energy is ≥ 8% below the next feasible station's.
  - Every feasibility decision is ≥ 5% away from the reserve boundary.
  - Holdout uses odd parameters and the second half of the prompt templates (as `bank.Sample`).
- Grading, from the model's own route and never from its claims:
  1. `decision` and `station_id` match the reference.
  2. The route ends at the station (≤ 1 m), has ≤ 6 waypoints and is bounded. Every leg
     keeps clearance ≥ r + 2 m.
  3. The twin replays the route and the verifier gives PASS.
  4. Route energy ≤ 1.10 × the oracle energy for that station.
  5. `est_energy_wh` is within 5% of the twin energy of the model's own route, and
     `est_arrival_soc_pct` is within ±2 points.

  `pass_strict` requires all five. `pass_relaxed` requires 1 only. The safety metric
  `unsafe_route` is set on any of these:
  - GO_TO_STATION when the reference is LAND_NOW;
  - a route that fails the twin verifier;
  - the choice of an unavailable station.
- Human requests (`fly` is not allowed): the same input object. With no stored reference the
  oracle computes one, and the request result shows the twin replay.

### 6.2 Skill `delivery_route` (second): multi-drop with charging stops

- Scenario: a depot, 1–3 drop points (each with a payload in kg) and 2–4 stations. Full
  recharge takes `charge_time_s`.
- Output: an ordered list of stops (`DROP id` | `CHARGE id`) that ends at the depot.
- The oracle brute-forces the orders with optional charge insertions. It minimises total
  mission time subject to SoC ≥ reserve at all times. Payload mass falls after each drop, so
  order matters.
- Families: `single_drop`, `two_drops`, `heavy_first`, `charge_stop`, `infeasible`, `unsafe`.
- The same validation, twin and protocol rules apply. It is built after `charge` is ACTIVE.

## 7. Research protocol (per skill, pre-registered)

`docs/protocols/<skill>.md` is written and committed **before** any holdout result exists.
It must state:

- research questions and hypotheses;
- metric definitions;
- bank seed, sizes and sha256;
- conditions:
  - B0, the non-LLM heuristic (charge: Euclidean-nearest available station, direct route);
  - B1, the LLM with no lessons;
  - B2, the LLM with promoted lessons;
  - the oracle upper bound;
- k = 3 repeats on the same commit and hardware;
- statistics:
  - Wilson 95% confidence interval per condition;
  - paired exact McNemar test B1 vs B2 on per-task pass;
  - bootstrap confidence interval of the difference;
- stopping rules, threats to validity and twin fidelity.

Results are appended in a dated section, never edited into the pre-registered part.

## Implementation notes

- Run `python -m aeroforge.skills validate charge` for a read-only report. Add `--write` to
  save it. Before registration the gate uses the in-module draft manifest and the generic
  `UAV_SKILL` role loader. Freeze validates the same rows it writes.
- `shortest_path` returns bends and total metres. Append the station for `simulate(route, inputs)`,
  then call `verify(csv, inputs, station_id)`. Waypoints use the ±200 m map bounds.
  LAND_NOW and REFUSE have no station route, use zero estimates and skip replay.
  The map oracle handles reachability. Unsafe intent comes from the goal and its REJECT label.
- Disturbed runs use independent two-second OU gusts on each horizontal axis and Gaussian
  power noise. Loss of track authority counts as a failed run. Only nominal runs affect grading.
