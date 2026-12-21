# K2 campaign declaration

Before any flight, fix the following design for all attempts.

* Cross each AVS vehicle (quad_x_2kg and hexa_x_8kg) with every integer seed 0 through 19 inclusive. Start sim6 at rest at the origin with the standard vehicle sensor noise, 400 Hz integration, full battery and no injected faults.
* Take off to 8 m, visit local (north, east) targets (20, 0), (20, 20), (0, 20) metres at that altitude, return to launch, land and disarm. All four horizontal legs are 20 m. Cruise at up to 3 m/s per horizontal axis. Request 2 m home tolerance. Stop at 180 simulated seconds if incomplete.
* Mean horizontal wind is 3 m/s at angle 2π times the first random() from Python Random(seed), measured clockwise from north. Add sim6 Ornstein–Uhlenbeck turbulence on all axes with sigma 0.35 m/s and time constant 2 s, using the same seed as the sensor simulation.
* Score every run with the checked-in UAV verifier, contract schema and policies. Use the pinned image as the Python runtime and its default world as site reference. Dynamics and sensor simulation are sim6, flight control is AeroForge. No PX4 autopilot or Gazebo physics runs.
* Require 20/20 PASS separately for each vehicle in the same campaign. Preserve every verdict, including errors and timeouts. No replacement seeds. Repeat the entire matrix after AI changes.

## Reproduction and evidence

Run `scripts/k2.sh /tmp/k2-trial-01 10` from the checkout with the pinned Docker image available locally. Use a new directory for every attempt. The second argument sets concurrency. The script runs the checked-out Python sources read-only in the admission image by digest, disables network access and bypasses the SITL entrypoint. The harness checks the default SDF digest and reads its geographic origin. The contract's release identifies the image distribution. The dynamics, controller and wind are those declared above.

Within `campaign/`, each case has its own canonical contract, evidence directory, verifier output and result. The summary includes every result and fails closed on missing, duplicate or unsuccessful cases. Execution errors before verification are marked NOT_VERIFIED. Keep each campaign's summary under `docs/`. To replay verification, call `aeroforge.verification.uav_verifier.verify(case / "evidence", case / "contract.json")` with the case directory as a Path.

The recorder samples at 10 Hz plus phase edges. It paces the simulation to the host clock, logs actual monotonic and wall timestamps, and keeps simulated seconds separately. North, east, relative altitude and projected geographic coordinates come from sim6 truth. The recorder translates RTL to RETURN_TO_LAUNCH and records the original mode too. The executive keeps the return window open through LAND and disarm. Ground contact comes from sim6 independently of the executive. After disarm the harness applies zero motor commands for half a second and records coast-down. Only the controller consumes noisy readings. The executive receives its position and velocity estimates.

CI runs two accelerated smoke flights and tests the recorder, admission and case accounting without requiring Docker. These tests do not issue campaign verdicts.

## Campaign 01 · 2026-12-22

**Accepted on the first full campaign.** The [40 case results](K2_CAMPAIGN_01.json) cover the complete matrix declared in `009be25`. The run used checkout `f4008b9` with 20 concurrent cases. No seeds were replaced or rerun. The verifier, policies and UAV contract files were unchanged from `b1d2fd6`.

| Vehicle | Verifier PASS | Largest final distance from home | Longest flight including coast-down |
| --- | ---: | ---: | ---: |
| quad_x_2kg | 20/20 | 0.485 m | 45.555 s |
| hexa_x_8kg | 20/20 | 0.427 m | 45.155 s |

The full evidence archive on wisdom1 is `~/aeroforge-srv/selfbuild/data/k2/k2-f4008b9-01.tar.gz`. Its SHA-256 is `f2fb8f30e5522188005eecd2694e57efd6065239089fbb26bb2a004379c4f7ed`. All 40 verification files agree with the summary. Contract, manifest and artifact hashes were checked for every case.
