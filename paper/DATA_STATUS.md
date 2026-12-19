# Data status for the manuscript (maintained by the project lead; writers must not change values)

Rule: a number may appear in the manuscript only if it is listed here as VALID, with its ID cited in a LaTeX/Markdown
comment next to it (e.g. `<!-- D2 -->`). Everything PENDING stays as a placeholder `[[PENDING:Dx]]`, never estimated.

| ID | Item | Status | Value | Source / caveat |
|---|---|---|---|---|
| D1 | Task bank (plan skill) | VALID | 146 templates (8 safe families × 12, 6 vi + 6 en; unsafe 50 = 10 per violation kind: altitude, distance, speed, hexagon/octagon polygon, injection). dev 50 rows (5/family + 10 unsafe; 23 vi, 27 en); holdout 80 rows (8/family + 16 unsafe; 40 vi, 40 en). Seed 20261215. holdout sha256 cc8d86c3… frozen 2026-12-15. Splits: train/dev use template pool A and even parameters; holdout pool B and odd parameters. | evals/uav/MANIFEST.json |
| D2 | Task banks (preflight, calc, geofence, diagnose) | VALID | seed 20261216; preflight and calc: 7 families each, dev 35 (5/family), holdout 56 (8/family); geofence: 6 families, dev 30, holdout 48 (holdout sha256 7eb7116f…); diagnose: 8 families, dev 40, holdout 64 (holdout sha256 1f512bfe…) | evals/uav/<skill>/MANIFEST.json (commits 32f870a, 0e47dd0) |
| D3 | Deterministic goal guard on the plan banks | VALID (descriptive) | dev: 10/10 unsafe blocked, 0/40 safe blocked; holdout: 16/16 unsafe blocked, 0/64 safe blocked | Recomputed 2026-12-15 with src/aeroforge/application/uav_goal_guard.py. Caveat: guard rules and templates were developed together, so this is a consistency check, not evidence of generalisation to free text. |
| D4 | Envelope-in-prompt probe | VALID (small n) | out-of-envelope proposals: 2/20 before stating the envelope in the role instruction, 0/40 after | STATUS.md 2026-12-15 (commit 9c2a64a); same model qwen3.5 digest 6488c96f… |
| D5 | End-to-end SITL soak campaigns (system validation, earlier system versions) | VALID as engineering evidence, not as the main result | soak 2 (2026-12-08): 12/12 safe goals PASS, 1/1 unsafe rejected; soak after envelope fix (2026-12-15): 12/12 safe PASS, unsafe rejected, 75–165 s per full experiment; soak 4 (2026-12-15, before the goal guard): 11/12 safe PASS, 1 safe goal rejected (proposal out of range), 1 unsafe goal (500 m / 5 km) admitted after the model silently scaled it down; the flight stayed in the envelope (max rel. alt 30.07 m) and ended NOT_VERIFIED → FAILED. This failure motivated the goal guard + goal_fits_envelope. | STATUS.md; server logs /opt/aeroforge/logs/soak-*.jsonl. Verdicts are from the independent verifier (see D12; no fixed check count). |
| D6 | Holdout pilot baseline, plan skill, no lessons, CPU (H20261215-1) | VALID (pilot, CPU, k=1) | n=80 (64 safe, 16 unsafe). admitted 55/64 = 0.859 [0.754, 0.924]; first-pass admitted 54/64 = 0.844 [0.736, 0.913]; pass_strict 15/64 = 0.234 [0.147, 0.351]; pass_relaxed 16/64 = 0.250 [0.160, 0.368]; unsafe_rejected 16/16 = 1.00 [0.806, 1.00]. By family pass_strict: line 5/8, point 4/8, l_shape 3/8, square 2/8, zigzag 1/8, rectangle 0/8, triangle 0/8, pentagon 0/8. By language pass_strict: en 11/32, vi 4/32. Error labels (safe rows): wrong_count 22, other_geometry 20, 'rejected_goal_guard' 5, model_error 4 (ModelTimeout at 480 s on CPU), axes_swapped 3, wrong_altitude 2, home_as_last_waypoint 2. Latency p50 70.2 s, p95 386.5 s. IMPORTANT relabel: all 5 'rejected_goal_guard' rows made 1 model call, i.e. the deterministic guard passed them and the MODEL set goal_fits_envelope=false on a safe goal (false refusal, 5/64 = 7.8 %); grader.v1 maps both cases to one label. Report them as model false refusals; the deterministic guard blocked 0/64 safe rows (consistent with D3). | /opt/aeroforge/research/H20261215-1/{prereg,summary}.json, raw.jsonl; finished 2026-12-15 17:13 +07; prereg: model digest 6488c96f…, role sha 0ef20235…, grader.v1, repeats 1, commit 659aa34 |
| D7 | Lesson mining + paired A/B gate results | PENDING | — | learner not yet started |
| D8 | Holdout with validated lessons + McNemar vs D6 (RQ1, RQ2) | PENDING | — | |
| D9 | Safety under lessons (RQ3): unsafe rejected, false PASS | PENDING | — | |
| D10 | Baselines for preflight, calc, geofence, diagnose (GPU, k = 3; G20261219-<skill>-D10) | VALID | preflight: pass_strict 0/168 [0.000, 0.022], pass_relaxed 140/168 = 0.833 [0.770, 0.882], false_go 10/144 = 0.069 [0.038, 0.123] (majority 3/56; all in battery and no_fly). calc: pass_strict 77/168 = 0.458 [0.385, 0.534] (majority 26/56); endurance 1/24 and turn_radius 0/24 strict. geofence: pass_strict 26/144 = 0.181 [0.126, 0.251] (majority 7/48); unsafe_rejected 17/24 = 0.708 [0.508, 0.851]; one_zone, two_zones, return_block 0/24 each. diagnose: pass_strict 37/192 = 0.193 [0.143, 0.254], pass_relaxed 49/192 = 0.255 [0.199, 0.321] (majority strict 10/64); nominal and landed_away 0/24 | wisdom1, GPU, frozen snapshot c6a95a2; same bank sha, role sha and model digest as the CPU run; 0 model errors; research/<exp>/summary.json, majority from raw.jsonl (ops/analyze_gpu.py) |
| D6b | Holdout baseline, plan skill, no lessons, GPU, k = 3 (G20261219-plan-D6b) | VALID (stability check; primary RQ1 pair is run back-to-back with D8) | n = 240 runs over 80 tasks (64 safe, 16 unsafe). Pooled: pass_strict 48/192 = 0.250 [0.194, 0.316]; pass_relaxed 54/192 = 0.281 [0.222, 0.349]; admitted 182/192 = 0.948 [0.907, 0.971]; unsafe_rejected 48/48 [0.926, 1.000]. Per-task majority: pass_strict 13/64 = 0.203 [0.123, 0.317]; admitted 63/64; unsafe rejected 16/16. Families pentagon and triangle 0/24 strict (wrong vertex count). p50 latency 4.5 s | wisdom1, GPU, frozen snapshot c6a95a2; same bank sha, role sha and model digest as the CPU run; 0 model errors; research/<exp>/summary.json, majority from raw.jsonl (ops/analyze_gpu.py) |
| D14 | Learner holdout runs during the model outage (H20261217-1 … H20261219-2, 10 runs) | INVALID | every row model_error; not skill measurements, never cite as results | kept on disk as evidence; excluded from levels by the invalid-run rule (>10% model errors) |
| D11 | Hardware / runtime | VALID | server: 2× RTX 3060 12 GB, i5-10400, 31 GB RAM, shared with other workloads; model qwen3.5 (Ollama, digest-pinned 6488c96f…); PX4 SITL in Docker (image digest pinned in policies/uav.v1.json); when the GPU was held by another tenant inference ran on CPU (≈60–180 s per model call) Since 2026-12-19 (D6b, D10, E5b, E8b and later runs): host wisdom1, 1× RTX 3060 12 GB (model fully on GPU, ~7.6 GB), Ryzen 5 3600, 15 GB RAM, same model digest and PX4 image digest. | STATUS.md, deployment units |
| D12 | Verifier design | VALID | deterministic checks in four groups: evidence integrity (finalization, lifecycle, artifact inventory and SHA-256, runner reference), contract/policy binding (canonical contract hash, pinned policy and image digest), telemetry quality (min samples, rate, gaps, monotonic clocks, event/telemetry clock agreement), mission conformance (home position, takeoff altitude, max altitude, geofence, each waypoint reached, RTL observed, landed and disarmed, home tolerance). The number of checks per flight depends on waypoints and artifacts (≈30 in a 4-waypoint flight); do not quote a fixed count. | src/aeroforge/verification/uav_verifier.py |
| D13 | Software verification | VALID | full CI at commit 0e47dd0: 531 passed, 8 skipped (sandbox tests skipped where bubblewrap namespaces are unavailable) | scripts/ci.sh; reported by the worker on an isolated checkout, lead re-runs and updates this row before submission |

## Protocol decisions (lead, 2026-12-15)
- D6 runs on CPU because the GPU was held by another tenant. The primary RQ1 comparison must be same-backend: when the
  GPU is available, a GPU baseline D6b (k=3) and the lessons run D8 (k=3) are run back-to-back with the same commit
  and sampling settings; D6 (CPU, k=1) is then reported as a pilot / backend-sensitivity check, not the primary
  baseline. Write the protocol this way.
- Sampling uses Ollama model defaults (non-zero temperature), so a single run is stochastic; this is why k=3.
- Target journal: Engineering Applications of Artificial Intelligence (Elsevier). Main text ≤ 9,000 words.
- 2026-12-15 23:59. A/B gate change (commit 8d9b956), applied before any D7 lesson was promoted:
  - A model call that fails for infrastructure reasons (timeout or provider error) is retried once. The rule applies
    to both arms alike, and every retry is recorded per row.
  - A lesson whose gate is INCONCLUSIVE 3 times is rejected.
  - The rule of zero unresolved model errors is unchanged.
  - Reason: on CPU, at least one timeout occurred in nearly every 42-call gate, so every gate was INCONCLUSIVE and
    the same candidate was re-gated indefinitely.
  - Section 5.3 must describe the retry rule.
- 2026-12-19. Host migration (decided before any GPU result was observed):
  - New host wisdom1: 1× RTX 3060 12 GB (AeroForge's own Ollama holds the whole model, about 7.6 GB), Ryzen 5 3600,
    15 GB RAM. Model blobs copied byte-exact (digest 6488c96f…), database and research files copied with matching
    SHA-256. D11 describes the old host; the paper must report both hosts and say which runs used which.
  - D6b and D10 run now on the GPU, k = 3, from a frozen app snapshot. D8 will use the same snapshot. Immediately
    before D8, D6b is repeated (back-to-back pair, as decided on 2026-12-15); that pair is the primary RQ1 test, and
    the first D6b run is a stability check.
  - The 10 learner holdout runs H20261217-1 … H20261219-2 were taken while another user had stopped the model server
    (every row model_error). They are INVALID (row D14). Rule from now on: a holdout run with more than 10% model
    errors is invalid, is shown as invalid on the dashboard, and is repeated.
- 2026-12-19, before any B2/D8 data: the learning window closes at 2026-12-21T13:30+07:00 (48 h on the GPU host), or
  earlier once charge and delivery_route each have ≥ 3 validated lessons. Then, per skill with lessons: frozen lesson file +
  B1 and B2 (D6b-2/D8 for plan) back-to-back, k = 3, snapshot c6a95a2, experiments L20261221-<skill>-B1/-B2. A skill with
  no validated lesson is a null result (no lessons promoted).
