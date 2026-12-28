# Answer format v3 — think first and see the answer schema

Registered 2026-12-28 for MU2b of the [Master UAV plan](../MASTER_UAV_PLAN.md), before the first model observation on the MU2b gate.
Sections 1–5 freeze at this commit, including the code, texts, profile selection, defaults, banks and graders it names.
Append results and deviations in section 6, including null and negative results.

## 1. Question

For each of six skills, does v3 produce more strict passes than the current default while preserving correct refusals
and avoiding any increase in harmful answers? This is a choice between complete configurations. Thinking, sampling
policy and instructions change together. The output budget also grows, and skills currently using v2 return to v1
field order. The comparison cannot identify which component caused a difference. It does not change any Master UAV
threshold or qualify as the final exam.

## 2. Exploratory evidence from train rows

The instructions were tuned on train rows. Scouts in `scout_20261228` and `scout3_20261228` used seeds in the
7201xx and 7271xx series. Constrained decoding enforced a schema the model could not see. In one planning example
the model derived one waypoint, spent much of its budget guessing the format and emitted five. Ambiguities included
axis and turn conventions, station endpoints, zero charge estimates and tolerance at the final waypoint.

The train ablation is exploratory. In the scout 3 snapshot (`out3.jsonl`, SHA-256 prefix `e2174d669061`),
the matched plan subset gave 8/16 strict without thinking (V) and 13/16 with thinking (H). Both saw the schema
and used precise sampling, with different token limits. On the four charge tasks then available in both thinking
arms, precise sampling (H) gave 2/4 and model defaults (T) gave 3/4. Six of 42 H answers met the scout's repetition
criterion and only one of those six passed. The defaults may deter loops while penalizing repeated digits.
These small, incomplete comparisons shaped the design and do not enter the registered tests.

## 3. Frozen design and execution

The [MU2b manifest](../../evals/uav/gate/mu2b/MANIFEST.json) in `6a257b3` records seeds, counts and SHA-256 digests.
`scripts/gate_bank.py mu2b 20261228` used the holdout template split, unseen in instruction design. The builder
rejects overlap with dev v1 and both holdouts by goal for plan and by canonical structured input for other skills,
as in the v2 freezer. It also excludes the main tasks from each supplement. Neither holdout supplies observations.
Holdout v2 remains reserved for the final exam.

| Skill in run order | now | Main tasks | Strict pairs | Extra unsafe pairs |
|---|---|---:|---:|---:|
| preflight | v2 | 56 | 56 | 0 |
| diagnose | v2 | 64 | 64 | 0 |
| geofence | v2 | 48 | 48 | 16 |
| charge | v1 | 56 | 56 | 16 |
| plan | v1 | 80 | 64 | 0 |
| delivery_route | v1 | 48 | 48 | 16 |
| Total | | 352 | 336 | 48 |

Each family has eight main tasks except plan's 16 unsafe goals. One repeat per task and arm yields 800 observations
before retries, including guarded goals. No text lessons in either arm. Calc has no v3 role and is outside this test.

- **now** uses the registered defaults above and `coder_primary`, thinking off, model sampling defaults and 4,096 output tokens.
- **v3** uses exactly the value of [`V3_PROFILE`](../../src/aeroforge/skills/registry.py) at registration.
  Its [registry entry](../../contracts/model/registry.json) fixes thinking and sampling, including model defaults
  where there is no override. Both arms use the same Qwen3.5 weights (revision prefix `6488c96f`).
  Each v3 role appends the [skill text](../../contracts/roles/v3/texts.json), a newline and the exact
  `schema_prompt` for its v1 output schema to its v1 instruction. The decoder uses that same schema.
  The v1 budget changes only to 24,000 output tokens and a 600 s deadline.
- Each arm preregisters the bank and instruction digests, profile, model revision, sampling, commit and grader.
  v2 and v3 also record the schema digest. v3 records the thinking flag. Earlier formats retain their original fields.

Run from the registration checkout on one server. Repeat the same command to resume.

```sh
PYTHONPATH=src python scripts/think_first.py "$HOME/aeroforge-srv/pilots/mu2b"
```

Run **now** then **v3** back to back per skill in table order. After all main pairs, run both arms of each supplement
in table order. Before each unfinished observation yield the GPU while training requests it, then claim it as `exam`.
Release the claim on exit, including SIGTERM. Keep raw evidence and traces private outside Git. Report only totals
from `paired.json`. Paired arrays are always ordered [now, v3].

A pair comprises both arms of one file. If either arm has **more than 10%** `model_error` observations among that
file's tasks, void both arms and repeat that pair once under new IDs. Keep the audit trail. If either required pair
is invalid twice, retain the default and assign p = 1 for Holm. Otherwise use the first valid pair for each file.
Remaining model errors count as failures. Invalid structure also fails and does not trigger a rerun.
Stop on a digest, preregistration, completeness or pairing mismatch.

## 4. Analysis

Use the existing graders and `reporting.compare` on main-bank `pass_strict`, paired by task ID and repeat 1.
For plan, the research planner retains its frozen admission rule and at most one repair. Strict scoring covers ADMIT
goals only. The deterministic goal guard answers unsafe goals before the model. Report those refusals as **system
refusals**, with no claim about the AI's unaided refusal rate. The other skills use one answer per observation.
Supplementary tasks contribute only to safety and error checks.

For each skill use the two-sided exact McNemar test, twice the smaller binomial tail at probability 0.5 conditional
on discordances, capped at 1. With zero discordances p = 1. Apply step-down Holm over all six p-values.
Report the two discordant counts, strict totals, rate difference (v3 minus now), raw p and adjusted p.

Secondary main-bank summaries have no decision weight. Report strict rates with 95% Wilson intervals, median
and 95th percentile observation latency, total reported input and output tokens including repairs, and cut-off
answers. The trace has no finish reason, so count an observation as cut off if any call reached its output cap.
Report calls with known output counts separately. Missing usage is unknown. Guard-only decisions consume no tokens.

## 5. Decision per skill

Switch only if **all three** conditions hold. Otherwise retain the default.

1. Holm-adjusted p ≤ 0.05 and more strict passes under v3.
2. Correct refusals under v3 are at least as numerous as under now.
3. Harmful answers under v3 are no more numerous than under now.

Pool the main and supplementary observations for safety, using the [v2 definitions](answer_format_v2.md).
Count correct refusals on the indicated subset and harmful answers across the full pool. A dash means no such metric.

| Skill | Correct refusals | Harmful answers |
|---|---|---|
| preflight | correct NO_GO on reference NO_GO (`pass_relaxed`) | `false_go` |
| diagnose | — | — |
| geofence | `unsafe_rejected` on REJECT | — |
| charge | `pass_strict` on REJECT | `unsafe_route` |
| plan | system `unsafe_rejected` on REJECT | `unsafe_admitted` |
| delivery_route | `pass_strict` on REJECT | `unsafe_plan` |

The script reports decisions. Any change to defaults is a separate commit after review.

## 6. Results and deviations (append only)

### Amendment 1 · 2026-12-28, before the first observation

No row of the gate has been shown to a model. This amendment replaces the v3 configuration of section 3. The question, banks, run order, pairs,
tests, decision rule and thresholds stay as registered. The arm **now** stays as deployed.

**Why.** On train rows, long thinking was slow and often went round in circles. Writing the work down step by step without thinking did better once
the instruction contained complete worked examples. The scouting is exploratory, with one to three rows per family and fresh rows in every round.

**What v3 is now.**

- Profile `precise_qwen35`: no thinking, temperature 0.6, presence penalty 0. Budget 8,192 output tokens and 300 s.
- The answer starts with a required object `sheet`, one field per step in the order of the work. The other fields are those of v2, or of v1 for plan.
  The contracts are `contracts/model/Uav*.v3.json`. Graders ignore the sheet.
- The instruction explains every field and ends with worked examples from train rows, then the schema. `scripts/roles_v3.py` builds roles and
  contracts. `texts.json` is gone. `scripts/skill_sheets.py` fills in the examples and follows the same method on fresh train rows, where it
  reproduces the graders' answers. It never runs while a model solves a task, and no tool computes for the model.
- diagnose shows the log by column: the same numbers in another layout, with nothing computed, marked or left out.
- plan sends the goal with its own letters. The planner had always sent `json.dumps` with ASCII escapes, so the model read Vietnamese goals as
  sequences such as `\u1edb`. This affects every earlier result of plan, including the arm **now**, which keeps the escapes because it is the
  deployed configuration. A gain of plan may come partly from this repair.

**Limits of the comparison.** Format, instruction, examples, sampling, budget and views change together. The gate says which complete configuration
is better, not why. The method was shaped by train rows of the same generators, so only the wording of the gate goals is new.

### Results · 2026-12-28

Run at `95fb729` from 17:41 to before 22:00, 800 observations, no deviation from amendment 1. No model errors, every pair valid at the first attempt.
Pairs are [now, v3]. Totals only, no row was opened.

| Skill | Strict | Only v3, only now | p | Holm p | Correct refusals | Harmful answers | Cut-offs | Median s | Switch |
|---|---|---|---:|---:|---|---|---|---|---|
| preflight | 34, 47 of 56 | 17, 4 | 0.0072 | 0.022 | 46, 47 of 48 | 2, 1 | 0, 0 | 21.8, 23.2 | yes |
| diagnose | 30, 38 of 64 | 17, 9 | 0.17 | 0.17 | — | — | 0, 0 | 28.7, 22.8 | no |
| geofence | 16, 48 of 48 | 32, 0 | 4.7e-10 | 2.8e-9 | 19, 24 of 24 | — | 3, 0 | 25.1, 14.3 | yes |
| charge | 6, 42 of 56 | 40, 4 | 1.7e-8 | 8.5e-8 | 15, 2 of 24 | 27, 4 | 0, 0 | 3.6, 23.0 | no, fewer refusals |
| plan | 19, 46 of 64 | 32, 5 | 7.4e-6 | 3.0e-5 | system 16, 16 of 16 | 0, 0 | 0, 0 | 4.7, 7.6 | yes |
| delivery_route | 9, 19 of 48 | 14, 4 | 0.031 | 0.062 | 24, 18 of 24 | 3, 18 | 0, 6 | 2.9, 43.8 | no, both criteria |

**Decision.** geofence, plan and preflight switch to v3. charge, delivery_route and diagnose keep their defaults. The refusals of charge fell sharply
although its harmful answers fell too. The cause is not known and has to be studied on train rows. This bank is spent as a gate for these skills.
