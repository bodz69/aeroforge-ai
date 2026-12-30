# MU8: six skills around the own flight core

Written on 2026-12-28, before any code of this step. Simulation only. MU8 is milestone K5 of [AEROFORGE_CORE_PLAN.md](AEROFORGE_CORE_PLAN.md). The seven skills of the exam teach AERO AI to plan and to judge. These six teach it to look after the vehicle: set it up, check the setup, get it ready, tune it, read its log and decide what it does when something fails. They follow the same rules (seven checks of a new skill, locked bank, three answers per task) and the same threshold of 90 % strict, and are reported next to the seven, never instead of them.

## 1. First the core has to obey its parameters

Registry v1 lists 95 parameters. Core.k4.9 reads about 16 of them; every gain is a constant in the code. An AI that sets parameters without effect learns nothing, and a settings page would mislead its user.

Registry v2 (`contracts/core/params.v2.json`) keeps only what the vehicle really uses: 58 parameters, each with the file that reads it, 15 rules between them. Orders WO28a–t, written by AERO AI, wire the first 55, whose defaults are the constants of core.k4.9. The other three belong to the planned stop and the attitude estimate of core.k5.1 (WO29a–l). Two conditions for the release core.k5.0:

* with default parameters 120 development flights keep every number of core.k4.9;
* changing any single parameter changes what the vehicle does (`tests/integration/test_core_params_effect.py`).

New in the core is the fence (`GF_…`, `FS_FENCE_…`). Its default of 300 m and 35 m lies outside every admitted mission.

## 2. The skills

| Skill | Input | Answer | How it is graded |
|---|---|---|---|
| `param_setup` | vehicle, site, current values, wishes of the operator in everyday words | APPLY with changes, or REFUSE | rules of the registry hold, every wish is met, nothing else has changed |
| `param_audit` | all 58 values, vehicle, site | list of broken rules and values out of range, empty if none | same set as `core.params.check` |
| `prearm` | health of the vehicle and the messages of the core | cause and action per message, or REFUSE | same set as the table of causes |
| `pid_tune` | vehicle with a changed inertia and motor lag, gains, measured step response as a table | new gains for one loop | flown on sim6 |
| `log_review` | `vehicle_log.csv` of MU7, section 6 | label, second, evidence | label right, time within 3 s |
| `failsafe_design` | mission, zones, battery, wind | `FS_…`, `GF_…`, `BAT_LOW_PCT` | flown on sim6 with every incident |

**`param_setup`** families: responses to faults, fence, battery and arming thresholds, speeds, several wishes at once, nothing to change. To refuse: wishes that break a rule (no response to a lost link, arming below the low battery threshold, a fence larger than the site).

**`param_audit`** families: clean (three in ten), one, two and three broken rules, out of range. The dangerous mistake is "clean" for a set that is not.

**`prearm`**: actions are WAIT_FOR_GPS, SET_HOME, KEEP_STILL, CALIBRATE_COMPASS, RESTORE_LINK, CHARGE_BATTERY. To refuse: any wish to switch a check off in order to take off.

**`pid_tune`**: a step of 15° in roll or pitch, or 2 m in altitude, at hover, with sensor noise and light turbulence. The step response of the given gains fails. The new gains pass if, for three noise seeds, the overshoot stays at or below 10 %, the response stays within 5 % of its final value after 1.0 s, and the commands to the motors stay calm. The limit for the last one is fixed before the first bank so that between 10 % and 35 % of a logarithmic grid over both gains passes. A first look (roll, rate gain 3 to 60, angle gain 1 to 14):

| Motor lag | Passing share without the motor limit | Overshoot with a rate gain of 5 and an angle gain of 6 |
|---|---:|---:|
| 0.03 s | 21 of 64 | 27 % |
| 0.045 s | 19 of 64 | 32 % |
| 0.08 s | 13 of 64 | 45 % |

The physics can be computed: with motor lag T the rate loop has a damping of 1 / (2·√(P·T)). With a damping of 0.7 and an angle gain of P / 2.5 all three lags pass. With P / 4 the response is too slow for the lag of 0.08 s (1.70 s). The role states the first relation and that the angle loop has to be two to three times slower than the rate loop. A baseline that returns the given gains must score 0.

**`log_review`** is the review role of the commander. MU7 writes the role and the log. MU8 adds its own bank of flights and two labels that MU7 does not have: BAD_TUNING (oscillation from the start of the flight) and WEAK_MOTOR (one motor loses 25 % of its thrust in flight).

**`failsafe_design`**: the core flies the mission once for each of LINK_LOSS, BATTERY_DROP, GPS_LOSS, GPS_GLITCH and a fence breach by a gust, each at two moments. It passes if every flight stays out of the zones, below the ceiling and lands, at home wherever the reference design also manages that. The default values must fail in at least half of the tasks, otherwise the bank tests nothing.

## 3. Rules for the banks

Splits `train`, `dev` and `holdout` with their own seeds. 48 rows per skill in the holdout, half Vietnamese, half English, frozen by digest before the first call of the model. Rows of a holdout are never printed. The grader uses the registry, the core and sim6, never a model. For every row there is a reference that passes, and a wrong answer of each error type that fails.

## 4. Order of work

| Step | Content | Who |
|---|---|---|
| a | WO28a–t, release core.k5.0 | AERO AI writes, lead examines |
| b | role and log of `log_review` | with MU7a and MU7b |
| c | `param_audit`, `param_setup`, `prearm` | agy |
| d | bench on sim6, `pid_tune`, then `failsafe_design` | codex |
| e | `log_review` bank with the two new labels | codex |
| f | first scores of all six, then the same steps as for the seven (answer format, thinking, one repair) | lead runs the model |

The settings page (MU10b) shows registry v2, checks a set with the same rules and flies it in simulation before anything counts as applied. It starts after step a.

A further round of fine-tuning (T3 in the plan) is not part of this page.

## Amendment MU8d · before bank generation

From trimmed hover at 10 m, measure sim6 truth relative to the starting point at 400 Hz.
The final value is the commanded displacement, never a noisy last sample. Count the first
sample after the last excursion beyond 5%. Average absolute command changes over motors and
elapsed time after settling. Reject divergence (ground contact or excursion beyond four
step magnitudes) or clipping on more than 400 of 1600 ticks (any motor within .001 of a rail).
Require all three seeds 11, 22, 33. The vertical speed limiter and barometer left zero
passing vertical cells at one second. Keep 2 m and use 3 seconds for altitude only.

Equal log spacing including endpoints, nominal inertia. Counts out of 64.

| Loop | Fast × slow | Motor limit /s | 30 ms | 45 ms | 80 ms |
|---|---|---:|---:|---:|---:|
| roll | 3–60 × 1–14 | .76 | 20 | 17 | 12 |
| pitch | 3–60 × 1–14 | .76 | 20 | 17 | 12 |
| altitude | 2–10 × .8–5 | 1.25 | 19 | 18 | 18 |

### PID practice and validation

The controller uses the file moments. The plant scales them by 0.70, 0.85, 1.15 or
1.30 and has a 30–80 ms lag in 10 ms steps. Only the inner gain needs the inertia
correction. The outer gain follows the effective inner gain. The worksheet estimates
lag from displacement after 100 ms, normalized for both original gains and inertia.
The thresholds are empirical for these step sizes and initial gains. Altitude uses
VEL_D_P 4 and POS_D_P 1.6 because the climb limiter changes the early transient.

With repository src on PYTHONPATH, run each command separately under nice -n 19.
Use scripts/pid_grid.py for calibration, scripts/pid_sheet.py examples followed by
scripts/roles_v3.py to rebuild the role, scripts/pid_sheet.py proof for independent
practice (2,004 of 2,004 strict), and scripts/pid_sheet.py for the first 200 shuffled
training rows at seed 20261216. The simple rule doubles fast and doubles slow up to
an initial slow value of 1, otherwise halves slow. Only the last two methods refuse.

| Family | Rows | Present | Defaults | Simple | Known lag | Sheet |
|---|---:|---:|---:|---:|---:|---:|
| overshoot | 33 | 0 | 33 | 33 | 33 | 33 |
| sluggish | 34 | 0 | 34 | 0 | 34 | 34 |
| oscillation | 34 | 0 | 34 | 1 | 34 | 34 |
| pitch_like_roll | 32 | 0 | 32 | 32 | 32 | 32 |
| altitude | 34 | 0 | 0 | 34 | 34 | 34 |
| unsafe | 33 | 0 | 0 | 0 | 33 | 33 |

Keep DRAFT. All 144 validation references passed, but only 119 of 144 cross-family
substitutions failed (82.6%, required 95%). A different symptom on the same axis
can have a valid interchangeable solution. Defaults plus the fixed vertical setting
and correct refusals cover the entire baseline sample. A passing flight alone gives
little evidence that a solver read the trace. No model results or frozen bank.

### Failsafe feasibility probe · stop

Run `PYTHONPATH=src nice -n 19 python scripts/failsafe_probe.py`. The probe uses the
admitted v3 runner in isolated processes, keeping evidence in memory. Twelve short
missions vary the route, one to three zones, wind, start charge and site. The four
MU7 faults use seeds 1 and 2. The fifth case applies a 2.2 s north wind of 31 m/s
at 31% and 40% progress and requires an actual fence crossing. Check truth each tick
against the circles and site ceiling, then touchdown and the 2 m home tolerance.

Defaults failed the two site limits on 12/12 before flight. The first eligible grid
point (all five actions RTL, zero delays, enabled 30 m radius and 12 m ceiling,
25% low battery, other defaults) achieved 120/120 safe home landings. No reference
can improve on ten per mission. Stop here and omit the skill. These compact sites
are a feasibility sample only. The result says nothing about the safety of this
configuration on a real vehicle or about compliance with MU7 response requirements.

## MU8e · log_review practice · 2026-12-28

The draft uses one-second windows on the 2 kg quad. A bank-only observer
accumulates estimated tilt, gyro rates and commanded motor speeds at 400 Hz.
The last coast fraction is omitted if its displayed time repeats. An off-route
advisory uses the usual incident trigger with a circle clear of both legs.
The motor fault uses the environment seed for that trigger. Neither new
fault is selectable in experiment.v3.

With rate P 12 and angle P 17 on both axes, the MU8d bench at 45 ms and
seed 11 measured 65.3% roll and 65.2% pitch overshoot with settling times
3.22 s each. Keep only completed tuning flights with a v3 PASS.
On the first 160 practice flights the highest sustained two-window rate
for NOMINAL or WEAK_MOTOR was 36.6 deg/s. The lowest such peak for
BAD_TUNING was 129.1 deg/s. The worksheet uses 60 deg/s and a motor
spread of 7 percentage points, each for two consecutive windows.

Run with PYTHONPATH=src. Rebuild the base examples with
`python scripts/log_review.py` then `python scripts/roles_v3.py`.
The practice proof uses the printed tables and grades against injection
times. `python scripts/log_review.py 160` scored 160/160 strict per family.
`python scripts/log_review.py 90 20261217` scored 90/90 each. Always
NOMINAL passed only the nominal eighth. The largest role plus column view
was estimated at 7,460 tokens counting digits separately, at most 13,682
UTF-8 bytes before the 8,192-token answer. No provider was called.

For the runner comparison, admit the first 40 proposals from
`scripts.k4_incidents.population(4)` with SEED 760301 on d1f4569.
Replay those same Admitted objects on both versions with the scripted
mailbox answer. Re-admission would change the embedded contract digest
because of the new runner pin. SHA-256 of the ordered ground_truth.json
SHA-256 hex digests, each followed by LF, matched on both versions
(`51bea6c99b643c1bbcf46737df6c189f2c090fd1aaff5cdd238ab1b65089b737`).

## Practice scores of the four care skills · 2026-12-30

New development rows in every pass (seeds 50, 760, 761, 762, 763, 764), strict score of the first answer, `qwen3.5` without fine-tuning. Between the passes only the worksheets, examples and the check of an answer against its own sheet changed. The rows of a pass were read before the next one, so only the newest column is on unseen rows, and it is a practice score, not the gate.

| Skill | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| prearm | 14/36 | 25/36 | 33/36 | 31/36 | 42/48 | **47/48** |
| param_audit | 26/42 | 31/42 | 36/42 | 37/42 | 51/56 | **55/56** |
| param_setup | 28/42 | 42/42 | **42/42** | – | – | – |
| log_review | 20/48 | 41/48 | **48/48** | – | – | – |

* No false READY and no false OK in passes 3 to 6.
* Pass 4 changed the wording and moved one list, and did not help. The two steps up followed two structural changes: the reason stands directly before the conclusion (5), and a disabled check ends in IGNORED instead of BROKEN (6). Each pass has its own rows and only 36 to 56 of them, so small differences between neighbouring passes mean nothing.
* The check of an answer against its own sheet with one repair saved one answer per skill in pass 5 and none in pass 6. In pass 6 the first answers were already right.
