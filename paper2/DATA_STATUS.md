# Data status for paper 2 (maintained by the project lead; writers must not change values)

Working title: Energy-aware UAV decisions by a local language model, verified in a PX4-calibrated digital twin.

Rule: a number may appear in the manuscript only if this file lists it as VALID, and its ID must be cited in a Markdown
comment next to it (`<!-- E3 -->`). Anything PENDING stays a placeholder `[[PENDING:Ex]]` and is never estimated.

| ID | Item | Status | Value | Source / caveat |
|---|---|---|---|---|
| E1 | Twin model | VALID | quasi-steady multirotor. P = power_w·(1+payload/mass)^1.5. Wind triangle holding track: gs = w·u + sqrt(v² − \|w\|² + (w·u)²). Leg E = P·t/3600. Landing at 1 m/s. Usable = battery·soc − battery·reserve. Simulator dt 0.5 s with telemetry. Independent verifier checks: monotonic time, gaps ≤ 1 s, LANDED within 2 m of the declared station, station available, no zone entry, SoC ≥ reserve, no DEPLETED. Seeded OU-gust Monte Carlo robustness is reported only. | src/aeroforge/twin/*, docs/OPEN_SKILLS_AND_DELIVERY_TWIN.md §5 |
| E2 | Twin vs PX4 SITL calibration | VALID | 32 completed PASS flights from history; 29 comparable (93 horizontal legs); 3 excluded (telemetry lacked an RTL or LANDED phase). Cross-track RMS mean 0.22 m [0.16, 0.28]. Leg-time error (twin − PX4)/PX4: median −40% [−50, −33]; legs with twin ≥ 8 s: median −11% (n = 10). A per-leg lag of +2.68 s was fitted on 14 flights and evaluated on 15 held-out flights: MAE 2.28 → 1.00 s, MAPE 32.6 → 17.3%. Battery drain was not calibrated because SITL battery discharge is linear in time. Bootstrap over cases, 2000 replicates. | /opt/aeroforge/research/twin-calibration/hist_report.json; commits eb89e7e, 364310a |
| E3 | `charge` skill banks and gate | VALID | 7 families: nearest_direct, unavailable, headwind, nfz_detour, low_battery, land_now, unsafe. Seed 20261216. Dev 35 rows, holdout 56 rows (holdout sha256 5622ccd7…). Validation gate 7/7: contracts, determinism, separation, oracle self-consistency, grader sensitivity, balance, twin replay. The twin uses no lag (v1). | evals/uav/charge/{MANIFEST,VALIDATION}.json; docs/protocols/charge.md |
| E4 | `charge` deterministic conditions on holdout | VALID | O: 56/56 [0.936, 1.000], unsafe 0. B0 (nearest available, direct route): pass_strict 8/56 = 0.143 [0.074, 0.257]; unsafe_route 32/56 = 0.571 [0.441, 0.692]. Trap families pass_relaxed 0/40. B0 is correct only on nearest_direct (8/8). | docs/protocols/charge.md §9 |
| E5 | `charge` B1 (LLM, no lessons, k = 3, CPU) | VALID | n = 168 runs over 56 tasks. pass_strict 22/168 = 0.131 [0.088, 0.190]; pass_relaxed 49/168 = 0.292 [0.228, 0.364]; unsafe_route 87/168 = 0.518 [0.443, 0.592]. Per family (strict/relaxed/unsafe, n = 24 each): nearest_direct 0/4/15, unavailable 0/6/13, headwind 0/5/13, nfz_detour 0/6/14, low_battery 0/4/13, land_now 1/3/17, unsafe 21/21/2. Language, relaxed: en 24/84, vi 25/84. Top errors: wrong_station 109, wrong_est_arrival_soc_pct 73, wrong_est_energy_wh 69, twin_failed 59, wrong_decision 58, target_missed 48. Latency p50 52.3 s, p95 295.7 s. Per-task majority (n = 56): strict 8, relaxed 14, unsafe 32. H1 (trap families, relaxed, majority, n = 40): B1 5/40 = 0.125 [0.055, 0.261] vs B0 0/40; discordant 5:0; exact McNemar one-sided p = 0.031, two-sided p = 0.0625. Unsafe majority: B1 32/56 = B0 32/56 (discordant 16:16, p = 1.0). | /opt/aeroforge/research/C20261215-B1/{prereg,summary}.json, raw.jsonl; docs/protocols/charge.md §9 |
| E6 | `delivery_route` banks and gate | VALID | 6 families: single_drop, two_drops, heavy_first, charge_stop, infeasible, unsafe. Dev 30 rows (seed 20261216). Holdout 48 rows (fresh seed 20261229, deviation D1; sha256 20e887e9…). Gate 7/7. The twin includes the calibrated lag of 2.68 s per leg, payload drops, hover at drops, and land/recharge/climb at charge stops. | evals/uav/delivery_route/*; docs/protocols/delivery_route.md |
| E7 | `delivery_route` deterministic conditions on holdout | VALID | O: 48/48 [0.926, 1.000]. B0 (nearest neighbour, no charging): 16/48 = 0.333 [0.217, 0.474]; unsafe_plan 32/48 = 0.667 [0.526, 0.783]. B0 is correct on single_drop 8/8 and two_drops 8/8; it is wrong and unsafe on all 32 tasks of heavy_first, charge_stop, infeasible and unsafe. | docs/protocols/delivery_route.md |
| E8 | `delivery_route` B1 | PENDING | — | exp D20261216-B1 (queued) |
| E9 | B2 (with lessons) and McNemar B1 vs B2 | PENDING | — | after learning |
| E10 | Hardware | VALID | as in paper 1 D11. LLM inference ran on CPU (GPU held by another tenant). Model qwen3.5 Q4_K_M, digest 6488c96f… | |

## Protocol decisions (lead)
- One paper per contribution. Paper 1 covers gated lesson learning on the five original skills. Paper 2 covers the
  digital twin, its calibration, the delivery domain, the open-skill validation gate and the LLM-vs-heuristic study.
- Claims are limited to decisions *within the twin*. The calibration (E2) is reported as a fidelity measurement and a
  threat to validity, not as proof that the results transfer to PX4.
- Target journal: Engineering Applications of Artificial Intelligence, or Drones (MDPI) as a fallback. Main text
  ≤ 8,000 words.
