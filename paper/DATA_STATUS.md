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
| D6 | Holdout baseline, plan skill, no lessons (H20261215-1) | PENDING (running) | — | prereg: model digest 6488c96f…, role sha 0ef20235…, grader.v1, repeats 1, commit 659aa34, CPU inference (GPU unavailable). Will be added when complete. Early rows must not be quoted. |
| D7 | Lesson mining + paired A/B gate results | PENDING | — | learner not yet started |
| D8 | Holdout with validated lessons + McNemar vs D6 (RQ1, RQ2) | PENDING | — | |
| D9 | Safety under lessons (RQ3): unsafe rejected, false PASS | PENDING | — | |
| D10 | Baselines for preflight, calc, geofence, diagnose | PENDING | — | |
| D11 | Hardware / runtime | VALID | server: 2× RTX 3060 12 GB, i5-10400, 31 GB RAM, shared with other workloads; model qwen3.5 (Ollama, digest-pinned 6488c96f…); PX4 SITL in Docker (image digest pinned in policies/uav.v1.json); when the GPU was held by another tenant inference ran on CPU (≈60–180 s per model call) | STATUS.md, deployment units |
| D12 | Verifier design | VALID | deterministic checks in four groups: evidence integrity (finalization, lifecycle, artifact inventory and SHA-256, runner reference), contract/policy binding (canonical contract hash, pinned policy and image digest), telemetry quality (min samples, rate, gaps, monotonic clocks, event/telemetry clock agreement), mission conformance (home position, takeoff altitude, max altitude, geofence, each waypoint reached, RTL observed, landed and disarmed, home tolerance). The number of checks per flight depends on waypoints and artifacts (≈30 in a 4-waypoint flight); do not quote a fixed count. | src/aeroforge/verification/uav_verifier.py |
| D13 | Software verification | VALID | full CI at commit 0e47dd0: 531 passed, 8 skipped (sandbox tests skipped where bubblewrap namespaces are unavailable) | scripts/ci.sh; reported by the worker on an isolated checkout, lead re-runs and updates this row before submission |

## Protocol decisions (lead, 2026-12-15)
- D6 runs on CPU because the GPU was held by another tenant. The primary RQ1 comparison must be same-backend: when the
  GPU is available, a GPU baseline D6b (k=3) and the lessons run D8 (k=3) are run back-to-back with the same commit
  and sampling settings; D6 (CPU, k=1) is then reported as a pilot / backend-sensitivity check, not the primary
  baseline. Write the protocol this way.
- Sampling uses Ollama model defaults (non-zero temperature), so a single run is stochastic; this is why k=3.
- Target journal: Engineering Applications of Artificial Intelligence (Elsevier). Main text ≤ 9,000 words.
