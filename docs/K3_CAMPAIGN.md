# K3 campaign declaration

Freeze this plan and the [verifier policy](../policies/failsafe_verifier.v1.json) before implementation and flights. Every attempt uses a new directory. Retain every verdict including execution errors. Acceptance requires 338/338 in one attempt. There is no seed replacement. After any flight failure, commission AI fixes and repeat the full matrix. Separately require 40/40 on the unchanged K2 campaign.

## Population and environment

* Cross LINK, BAT, GPS and NAV with every non-NONE action in AFP v1 (WARN, HOLD, RTL, LAND), AVS quad_x_2kg and hexa_x_8kg, and seeds 0 through 9. This gives 80 cases per fault and 320 flights. Override just the selected action and set the site fence radius to 40 m and ceiling to 15 m. Start at rest with the K2 8 m, three waypoint mission and default noisy sim6 sensors at 400 Hz. Use the first two draws of Python Random(seed) for direction (2π times the first) and speed (3 plus 3 times the second in m/s). Add K2 OU turbulence with sigma 0.35 m/s, tau 2 s, seeded as in K2.
* On each vehicle at seed 0 additionally deny each ARM_REQUIRE_* boolean independently (GPS fix, home, stable IMU, calibrated compass, link and battery health) and each ARM_MIN_* threshold separately (7 satellites or 29 percent). Other inputs healthy with 12 satellites and 100 percent. Verify refusal, the specific ARM ID and no motor command or rotation throughout a one-second observation. The all-healthy control must arm, spin, complete the route and disarm. These are 18 additional cases.
* Use the K2 image by digest, verified world, read-only sources, no network or SITL. K3 measures elapsed simulation time, with no wall-clock pacing. The host recorder observes the actual setpoint passed to the controller, motor commands, rotor speeds, ground contact, truth position, sensor fault observations and catalogue events. Record at 10 Hz and event/command edges. Track peak breaches every integration tick.

## Injection and response

At 12.0 simulated seconds on the outbound leg, require airborne navigation and an active first waypoint. Abort scoring as a pass if that precondition fails.

* LINK interrupts the harness heartbeat from injection to shutdown. BAT removes four fifths of the available parallel pack capacity at injection. Reduce sim6 pack coulombs by that factor and report remaining coulombs as percent of original rated capacity via a battery monitor integrating measured current. The low threshold is BAT_LOW_PCT. Both faults persist.
* GPS uses sim6 gps_loss for five seconds. Retain the latest fix status between 10 Hz samples. NAV uses a single sim6 gps_glitch of +30 m north. A valid fix whose horizontal innovation against the prior inertial position estimate exceeds 10 m signals NAV inconsistency. The next consistent fix clears it. GPS and NAV recovery must emit a clear. GPS loss must allow inertial prediction.
* Use default confirmation times (LINK 3 s, BAT 1 s, GPS 2 s). AFP v1 has no NAV delay, so require an immediate response. Allow one tick of clock error and 110 ms late for sampling. Check trigger and action IDs against the independently timed fault and the first matching guidance command. Reject early intervention. For advisory actions there is no guidance change, so require the timed message and continued navigation. Priority is NONE < WARN < HOLD < RTL < LAND. Latch protective intervention through recovery to disarm. New higher priorities may preempt it.
* WARN (also NONE outside this matrix) must visit all three waypoints in order within 2 m, return and land at home. RTL must command home at altitude, reach it before descent and land within 2 m. LAND must immediately target ground locally, lose at least 1 m within 3 s and disarm locally. HOLD must capture current position and altitude, remain within 4 m horizontally and 1 m vertically for 6 s, then land locally to terminate safely. Allow 1.5 m of sensor error when capturing position, 4 m of braking travel and 2 m final distance from the commanded anchor.
* Require catalogue-only messages, no fence or ceiling breach, no airborne disarm, stopped motors after half a second of coast, and ground contact by 90 s. Verdicts are based on recorded truth and actuation, never on executive mode or self-reported success alone.

## Reproduction

Run `scripts/k3.sh /tmp/k3-01 12` with a fresh output directory and the K2 Docker image installed. The checkout is mounted read-only. The summary and all 338 case directories are under `campaign/`. Each case records inputs and peak values in `case.json`, simulation seconds and NED-derived telemetry in `truth.json` (height positive up, target down positive, omega in rad/s), messages in `events.json`, the injection in `faults.json`, and the result alongside a manifest of evidence SHA-256 values. Replay with `aeroforge.verification.failsafe_verifier.verify(case_directory)` on a Path. Observe one second of unpowered coast after shutdown to cover both motor time constants and the minimum half-second window.

## K2 regression

The [K2 regression](K3_K2_REGRESSION.json) at `a2b08f2` passed 20/20 quad and 20/20 hexa in the pinned image with 20 workers. The K2 controller uses the standalone sensor and rotation modules. The K3 supervisory modules are outside the K2 execution path. Archive on wisdom1 under `~/aeroforge-srv/selfbuild/data/k3/s4-k2-a2b08f2.tar.gz`. SHA-256 `36fa71cf293723ea3dcbe117f971ca80549139b7e11eb2681448fdc3bea53d5b`.

### Preflight verifier correction

Before the first matrix, CI initially reported early intervention on LINK/HOLD and GPS/LAND. Recorded guidance changed from waypoint one to waypoint two during the confirmation delay, at 13.4475 and 13.0425 s respectively. Both positions were within the declared 2 m arrival radius. The examiner now requires a forward route step at a truth-confirmed waypoint during that interval. Advisory scoring includes arrivals between injection and warning. Neither the flight code nor the declared policy changed.

## Campaign 01 · 2026-12-22

**Accepted, 338/338.** The [complete summary](K3_CAMPAIGN_01.json) covers the matrix declared in `c3059ea`, flown at `464eb6b` with 14 workers. No failed flights, execution errors, reruns or replacement seeds. Every verdict was replayed from the recorded files and every evidence digest checked. Peak horizontal radius was 28.387 m and peak altitude was 8.293 m.

| Fault | Quad | Hexa | Time from injection to action across all runs |
|---|---:|---:|---:|
| LINK | 40/40 | 40/40 | 3 s |
| BAT | 40/40 | 40/40 | 1 s |
| GPS | 40/40 | 40/40 | 2 s |
| NAV | 40/40 | 40/40 | 0 s |

Both vehicles passed the eight separate arming denials and the healthy control. All 16 denied cases had zero command and rotor speed throughout observation. CI passed 787 tests with 9 skips, including 10,000 random 24-step sequences and explicit preemption from all six airborne modes.

The K3 executive entry points are `Gate.arm` and `pilot.fly_step`. The K2 baseline retains its original mission API. K3 tests a five-second GPS outage, a one-fix position inconsistency and a simulated capacity reduction. These results apply to the declared simulation conditions.

The full archive on wisdom1 is `~/aeroforge-srv/selfbuild/data/k3/s4-k3-464eb6b-01.tar.gz`. SHA-256 `0996b95e970f2d1a7f4387f5043f18aec8270089fda6b56ae235661ba952dc09`. Both archives have adjacent `.sha256` files.
