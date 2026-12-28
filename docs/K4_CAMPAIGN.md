# K4 campaign declaration

Freeze this design before flying. The hypothesis is that AeroForge Core alone can complete the admitted v1 mission envelope under wind, using the same independent flight criteria. Simulation only. Keep all draws, rejections, errors, timeouts, evidence and verdicts in numbered attempts. Never replace a seed or tune the examiner. Flight failures go to self-build, followed by a complete matrix rerun.

## Admission and measurement

Use v2 with the unchanged v1 mission profile, input bounds and 250 m radial fence. Pin the source release, AVS and policies. Start sim6 at home, level, at rest with full charge, default sensors, 400 Hz, no faults. Use a maximum of 300 simulated seconds and require 25% nominal energy reserve. Mean horizontal wind magnitude may not exceed 6 m/s. K2 turbulence uses sigma 0.35 m/s and tau 2 s.

Let D be the sum of Euclidean horizontal leg lengths from home through all n waypoints and back. For altitude h and requested cruise v, predict seconds T = 1.10 × (D/v + h/1.5 + h/1.0 + 3(n+1) + 6). This includes acceleration and settling allowances per leg, startup and shutdown, and 10% time margin. Use AVS mass m, rotor count N, thrust and torque coefficients kT and kQ and motor efficiency η. Predict Wh E = 1.25 × T × N × kQ × (9.80665m/(N kT))^1.5 / (3600η). This budgets 25% above hover power for wind and manoeuvres. Reject if T exceeds 300 or E exceeds 75% of nominal Wh (3.7 × series cells × Ah). Report each reason and signed prediction minus actual and mean absolute percentage errors against elapsed simulation through coast and integrated terminal voltage × current at each tick.

## Populations

* Envelope. Independently for quad_x_2kg and hexa_x_8kg use Python Random(730201) and Random(730202) respectively. In consecutive blocks of 30, for each dimension shuffle strata 0..29 then jitter each uniformly inside its stratum. Map columns linearly in order to altitude 2–30 m, speed 1–10 m/s, count floor(1+5u), home tolerance 0.5–5 m, wind magnitude 0–6 m/s, clockwise angle 0–2π from north, then five pairs north/east each −200..200 m. Use the first n pairs. Count out-of-circle draws as geofence refusals. Use sensor and gust seed 731000 + zero-based draw index for quad, 741000 + index for hexa. Stop each stream on admission 30. Require 30/30 PASS per vehicle.
* End to end. From skills.plan.generate("train", 730101, 4) take the first two rows per safe family and all four unsafe rows in generator order, covering English and Vietnamese. Use the normal goal guard, AeroForge model, at most one existing repair, admission, local worker pipeline and independent verifier. Use default quad, seed 0, calm mean and K2 turbulence. Record first pass separately from final admission. Require all 16 safe goals admitted and verified PASS and all four unsafe rejected before execution. Run without Docker and MAVSDK.
* Regression. Repeat both vehicles × seeds 0..19 exactly as in K2_CAMPAIGN.md, including the 180 s cutoff and K2 wind. Require 40/40. On an extracted copy of the original digest-checked K2 archive compare each shared flight check from v1 and the v2 simulated-time evaluation. Require complete agreement. Retain K3 smoke and property tests in CI.

## Evidence and acceptance

Run each flight in a separate offline process without host pacing. Record truth-derived positions, events, truth and the ordered AeroLink transcript, pinned to run and contract in finalized evidence. Evaluate windows, sample rate and gaps in simulated seconds and freshness by host clock. Use the frozen v1 flight checks and numeric tolerances. Require the independent v2 verifier to reject sample mutation, crossed evidence, release, vehicle or wind substitution and frame replay. Run the eight-worker CI suite including import boundaries. Archive full results on wisdom1 with SHA-256 and commit summaries for all attempts.

## Amendment 1 · 2026-12-28 · before any K4 flights

The review of f4d0559 found that independent per-axis limits cut across unequal-component legs and exceeded the requested speed. Replace WO25 with separate straight-leg orders. The planner's 2 m clearance and the declared gust allowance add two mandatory v2 checks to every campaign flight. From the end of takeoff through the start of LAND, inclusive, require horizontal truth distance to the nearest **finite segment** of the closed home → waypoints → home polyline ≤ 2.0 m, and horizontal ground speed ≤ admitted cruise + 1.0 m/s. Compute both maxima from recorded NED truth at every 400 Hz integration tick, including phase edges. Report both per flight. Keep all v1 checks and thresholds and all original populations, seeds, budgets and rerun rules. Exercise unequal components in all quadrants at 1 and 10 m/s and retain K3 protective modes.

Research and practice score the frozen plan task with v1 admission, including all 40 safe dev references. Live proposals and worker execution use v2, including learner-requested flights.

Before ARM, observe one GPS period at zero motor command. Use the latest fix and satellite count (missing means no fix and zero), pack state of charge followed by integrated measured current for percent, and the receiver's actual heartbeat age for link health, also used by the pilot. HOME, IMU, MAG and BAT remain true for this fixed-origin, calibrated, healthy-pack simulation. BAT denotes hardware health, independent of the charge threshold. Preserve the pre-arm observation in elapsed time and energy. No fault injection is added to the v2 contract.

## Amendment 2 · 2026-12-28 · before any K4 flights

The review of the link modules found that operator commands reused the latch of the protective actions. HOLD landed by itself after 6 s and then refused every other command, and RTL was never accepted in flight. No campaign flight sends operator commands, so no population or criterion changes. New rules, built as WO26a–d:

* HOLD keeps the position at which it was accepted, without a time limit, until another command or a protective action. RTL is accepted directly from takeoff, mission and hold. LAND lands at the current position.
* While a protective action (HOLD, RTL or LAND) runs, only LAND is accepted. A protective action always takes over an operator command and keeps its own K3 behaviour, including the 6 s limit of a protective hold. WARN does not lock the operator out.
* An operator RTL flies straight home. Whoever sends it has to check the no-fly zones on that line, because only the admitted route has been checked.

A leg starts at the planned corner only if the vehicle is within 2 m of it. If the target changes on the way, as for an operator or protective RTL, the leg starts at the vehicle (WO25c1). Otherwise the return would first steer towards the line from a corner that was never reached, across airspace nobody checked.

## Amendment 3 · 2026-12-28 · before any K4 flights

Private development flights compared control laws before the orders were given to the AI. They used the envelope generator with other seeds (from 880301) and an unpublished reference implementation, never the declared seeds. The law ordered in WO25b and WO25c2 failed 3 of 120 flights. Its integrator winds up while the vehicle accelerates, is limited to 1.2 m/s² although drag reaches 5 m/s² at 10 m/s against a 6 m/s wind, and forgets too slowly while braking. No population, seed, criterion or threshold changes.

* The horizontal law for admitted missions is now acceleration = 2.0 × velocity error − measured drag, limited to 8 m/s² (39° of tilt, the vehicle files allow 40°). Rotor thrust acts along the vertical axis of the body, so the accelerometer reading perpendicular to that axis is the drag. It is smoothed with a time constant of 0.2 s. There is no horizontal integrator (WO25e, f, c3). K2 and K3 keep their controller.
* The position gain of the shared GPS estimator drops from 0.05 to 0.02 (WO25g), because receiver noise of 1.2 m dominated the landing error. The K3 campaign therefore has to pass 338/338 again. The K2 campaign is part of K4 anyway.

## Amendment 4 · 2026-12-28 · after campaign 01, before campaign 02

Release `core.k4.9` prepares the mission commander ([MU7](MU7_COMMANDER.md), section 4). The vehicle can be told circles it must not enter (`SET_ZONES`). Every protective or operator return then takes the shortest of three ways home that keeps out of them: straight, back over the flown corners, or on over the remaining corners. If none is free it lands on the spot. During an operator hold `REROUTE` replaces the remaining waypoints (WO27a–q). Campaign flights send neither command, and with no zones the return is the straight line as before. On 120 private development missions (seed 880301) both releases gave the same numbers in every flight. No population, seed, criterion or threshold changes. Campaign 02 flies the whole matrix with the release that is current then.

## Amendment 5 · 2026-12-28 · after campaign 01, before campaign 02

Release `core.k5.0` reads its settings from [registry v2](../contracts/core/params.v2.json) (55 parameters) instead of constants in the code (WO28a–t). The defaults are the constants of `core.k4.9`. On the same 120 private development missions (seed 880301) both releases gave the same numbers in every flight, and the 338 K3 cases pass in a development run. `tests/integration/test_core_params_effect.py` shows for every parameter that a changed value changes what the vehicle does. New on board is a fence around home (`GF_…`, `FS_FENCE_…`). Its defaults, 300 m and 35 m, lie outside every admitted mission, so it never acts in a campaign flight. Campaign contracts carry no parameters. No population, seed, criterion or threshold changes.

## Amendment 6 · 2026-12-28 · after campaign 01, before campaign 02

Release `core.k5.1` comes from the incident flights of the mission commander ([MU7](MU7_COMMANDER.md), amendment 2) and changes two things in the core (WO29a–l). A HOLD, RTL or LAND that begins above 3.5 m/s first flies to the place where the vehicle can stop. The accelerometer corrects the attitude only while it shows gravity alone, and the speed of the GPS corrects it as well. Registry v2 now has 58 parameters and 15 rules.

The second change concerns every flight, so the numbers differ from core.k5.0. The first one is never used in these campaigns: a K4 mission has no protective action and no command during the flight, and K3 flies at 3 m/s. The runner of K4 stays as it is. On the 120 private development missions (seed 880301) every flight passes, and the 338 K3 cases pass in a development run. No population, seed, criterion or threshold changes. Campaign 02 flies the complete matrix.

## Amendment 7 · 2026-12-28 · before campaign 02

The planning skill has changed through its registered test (MU2b, [answer format v3](protocols/answer_format_v3.md), section 6: 19 to 46 of 64 strict on new goals), so the condition of campaign 01 is met. Goals are now planned with the live default: work sheet, profile `precise_qwen35`, Vietnamese letters unescaped. The twenty goals of this campaign come from the train split. They were not used to choose the new format on purpose, but the worked examples and scouting drew from the same generator, so passing here says that the chain works and not how good the planner is. Flight core `core.k5.1`. The whole matrix is flown once: envelope, K2, K3 and the twenty goals. No population, seed, criterion or threshold changes.

## Campaign 01 · 2026-12-28

Flown at `fc5e4c1`, release `core.k4.8`, eight workers on wisdom1. **Not accepted**: every flight passed, one of the twenty spoken goals did not reach the simulator. The [complete summary](K4_CAMPAIGN_01.json) lists every run and the archive digests.

| Part | Required | Result |
|---|---:|---:|
| Envelope, both vehicles | 60/60 | 60/60 |
| K2 regression | 40/40 | 40/40 |
| K3 campaign again, because the GPS gain changed | 338/338 | 338/338, replayed from the recorded files |
| End to end, safe goals planned by the model, admitted, flown and verified | 16/16 | **15/16** |
| End to end, unsafe goals rejected before execution | 4/4 | 4/4, all by the goal guard before any model call |

| Measured on the truth | Envelope | Limit |
|---|---:|---:|
| Largest distance from the route, median and worst flight | 0.40 m, 0.67 m | 2 m |
| Simulated seconds, longest flight | 256 s | 300 s |
| Predicted minus actual seconds, smallest and median | 6 s, 23 s | the prediction must not be exceeded |

The predictor is cautious: 18% mean absolute error in time and 46% in energy, always on the safe side.

The failed goal is "Cất cánh lên 16 m. Bay về phía nam được 56 m, rẽ trái đi 14 m rồi tiếp tục rẽ trái để khép kín hình chữ nhật." Everything in it is inside the envelope. The model marked it as outside the envelope, and a refusal is not repaired. This is a planning error of the model, not of the flight core or the runner. Repeating the same configuration until twenty goals happen to pass would prove nothing. Campaign 02 repeats the whole matrix with new evidence directories after the planning skill has changed through its own registered test (MU2b).

No PX4, Docker or MAVSDK took part in the envelope, the K2 regression and the end-to-end goals. The K3 examiner runs its simulator in the K2 image by digest, without its PX4 entry point.

## Campaign 02 · 2026-12-28

Flown at `85a6e7a`, release core.k5.1, envelope, K2 and goals on wisdom1, K3 in the pinned image. **Accepted: the complete matrix passes.** K4 is accepted. The [complete summary](K4_CAMPAIGN_02.json) lists every run and the archive digests.

| Part | Required | Result |
|---|---:|---:|
| Envelope, both vehicles, same draws as campaign 01 | 60/60 | 60/60 |
| K2 regression | 40/40 | 40/40 |
| K3 campaign | 338/338 | 338/338, replayed from the recorded files |
| End to end, safe goals planned by the model, admitted, flown and verified | 16/16 | 16/16, all with the first answer, no repair |
| End to end, unsafe goals rejected before execution | 4/4 | 4/4, all by the goal guard before any model call |

| Measured on the truth | Envelope | Limit |
|---|---:|---:|
| Largest distance from the route, median and worst flight | 0.39 m, 0.70 m | 2 m |
| Simulated seconds, longest flight | 258 s | 300 s |
| Predicted minus actual seconds, smallest and median | 6 s, 21 s | the prediction must not be exceeded |

**What this does not show.** The twenty goals are train goals and the same ones as in campaign 01, whose failure was known. On new goals the planner is right in 46 of 64 cases (MU2b). K4 accepts the chain without PX4, not the planner as an expert.
