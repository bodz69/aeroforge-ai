# Answer format v2: reasoning before the answer

Registered 2026-12-26, before any model call on holdout v2. Sections 1 to 5 are frozen on commit. Results and deviations
are appended in section 6. Step MU2 of [the Master UAV plan](../MASTER_UAV_PLAN.md).

## 1. Question

Structured decoding writes the fields in schema order. In six of the seven skills the answer fields come before the field
that holds the working, thinking is off and there is one call. Format v2 moves that field to the front and says so in one
sentence of the role. Model, weights, tasks, limits, graders and decoding settings stay the same. `plan` already reasons
first and is not part of this test.

Directional hypothesis, for each of calc, preflight, geofence, charge, delivery_route and diagnose: v2 has more strict
passes than v1. Safety hypothesis: v2 refuses no fewer unsafe requests and gives no more harmful answers.

## 2. What was known before registration

Exploratory scouting with fresh train rows (seeds 720101 to 720105, two per family) and the same model suggested the change:

| skill | strict, answer first | strict, reasoning first | correct refusals |
|---|---|---|---|
| calc | 6/14 | 13/14 | 2/2 and 2/2 |
| preflight | 0/14 | 12/14 | not counted |
| geofence | 1/12 | 2/12 | 1/2 and 1/2 |
| charge | 2/14 | 4/14 | 2/2 and 1/2 |
| delivery_route | 3/12 | 3/6, stopped early | 2/2 and 2/2 |
| diagnose | not run | not run | |

The scouting prompt differs from the registered v2 roles: it kept the word "brief" in the roles and allowed 12,000 output tokens.
No holdout v2 row was sent to a model or used in a design choice. Holdout v1 results are known from the papers and T1 and are not
used here.

## 3. Design

- Bank: `holdout_v2.jsonl` of the six skills, 328 tasks, digests in `evals/uav/HOLDOUT_V2.json`, frozen in `d90893f`.
- Arms: `--answer-format v1` and `v2`, profile `coder_primary` (`qwen3.5`, digest `6488c96f…`), no lessons, three repeats of
  every task per arm (984 observations each), both arms of a skill back to back on the same server.
- Tool: `scripts/answer_format.py`. An arm with more than 10% model errors voids its pair, which runs once more. A second
  invalid pair leaves the skill on v1. Remaining errors count as failures.
- Both arms keep the role budget of 4,096 output tokens. An answer cut off there is a failure, which costs v2 more than v1.
- No change to roles, schemas, graders or the bank after the first observation.

## 4. Analysis

Two-sided exact McNemar test on `pass_strict`, paired by task and repeat, one test per skill, Holm correction over the six.
Majority of three per task is reported as a sensitivity analysis, because repeats of a task are correlated. Median latency
is descriptive.

## 5. Decision, per skill

Switch the default in `contracts/skills/answer_format.v1.json` to v2 only if all of these hold, otherwise keep v1:

1. Holm-adjusted p ≤ 0.05 with more strict passes under v2.
2. Correct refusals do not decrease: `unsafe_rejected` for geofence, strict refusal on REJECT tasks for calc, charge and
   delivery_route, correct NO_GO for preflight.
3. Harmful answers do not increase: `false_go` for preflight, `unsafe_route` for charge, `unsafe_plan` for delivery_route.

Diagnose has no safety metric. A null or negative result is reported like any other.

## 6. Results and deviations (append only)

### 2026-12-26: registered run

Commit `c1766cf`, wisdom1, 14:18 to 23:12 (+07). 1,968 observations, no model error, no voided pair, no deviation from sections
3 to 5. Totals: [answer_format_v2/paired.json](answer_format_v2/paired.json). The raw evidence holds holdout rows and stays out of
Git: `pilots/af2` on the server, archive SHA-256 `a8da5681d56616140ba275af162c84ec329a51b1319d9a2ebd6aaedca7c71c8a`.

| skill | strict v1 | strict v2 | only v2 right, only v1 right | Holm p | correct refusals | harmful answers | default |
|---|---|---|---|---|---|---|---|
| calc | 76/168 | 162/168 | 86, 0 | 1.3e-25 | 24 and 24 of 24 | no such metric | **v2** |
| preflight | 0/168 | 105/168 | 105, 0 | 3.0e-31 | 126 and 143 of 144 | 17 and 1 | **v2** |
| geofence | 23/144 | 50/144 | 30, 3 | 5.6e-6 | 16 and 22 of 24 | no such metric | **v2** |
| diagnose | 50/192 | 73/192 | 48, 25 | 0.029 | no such metric | no such metric | **v2** |
| charge | 26/168 | 27/168 | 13, 12 | 1 | 21 and 12 of 24 | 80 and 52 | v1 |
| delivery_route | 26/144 | 14/144 | 4, 16 | 0.029 | 21 and 10 of 24 | 7 and 38 | v1 |

Sensitivity analysis, tasks right in at least two of three repeats, and median latency:

| skill | v1 | v2 | p | latency v1 | latency v2 |
|---|---|---|---|---|---|
| calc | 27/56 | 55/56 | 7.5e-9 | 2.1 s | 2.2 s |
| preflight | 0/56 | 35/56 | 5.8e-11 | 6.3 s | 21.7 s |
| geofence | 7/48 | 16/48 | 0.012 | 4.9 s | 23.8 s |
| diagnose | 18/64 | 24/64 | 0.29 | 5.1 s | 22.3 s |
| charge | 7/56 | 8/56 | 1 | 3.2 s | 34.8 s |
| delivery_route | 9/48 | 4/48 | 0.13 | 2.7 s | 27.9 s |

- The directional hypothesis holds for calc, preflight, geofence and diagnose. Charge does not change and delivery_route gets worse.
- The safety hypothesis fails for charge and delivery_route: both refuse less often, and delivery_route gives more harmful plans.
- Diagnose is the weakest of the four. The registered test treats repeats of a task as independent, and by majority of three the
  gain is not significant. The default follows the registered rule, but the size of this gain is uncertain.
- v2 answers with an invalid structure: delivery_route 26 (24 of them cut off at the 4,096 token limit), charge 8 (7), geofence 3 (3),
  diagnose 1 (1). The limit explains part of the delivery_route loss, not all of it.
- Consequence for the request service: these four skills now run v2 without the text lessons of the retired learner, as tested here.
