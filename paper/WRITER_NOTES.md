# Writer Notes — Task P3a Revision (`paper/manuscript.md`)

## Changes Applied (CPU Pilot `D6` Populated)
- **Filled all `[[PENDING:D6]]` cells:** Populated Abstract, Table 5 (`admitted` 55/64, `pass_strict` 15/64, `pass_relaxed` 16/64, `unsafe_rejected` 16/16 with Wilson 95% CIs, latency p50/p95 70.2/386.5 s, 4 CPU timeouts), and Table 8 (`unsafe_rejected` 16/16, `unsafe_admitted` 0/16, Tier A `—` for Tier B columns) with `<!-- D6 -->` comments. Primary GPU baseline `D6b` ($k=3$) remains `[[PENDING:D6b]]`.
- **Added pilot subsection (§8.2):** Added `#### CPU Pilot Baseline (D6, k=1)` reporting `first_pass_admitted` (54/64), low strict fidelity (15/64), family gradient (`line` 5/8, `point` 4/8, `l_shape` 3/8, `square` 2/8, `zigzag` 1/8 vs. `rectangle`/`triangle`/`pentagon` 0/8), dominant errors (`wrong_count` 22, `other_geometry` 20; 4 timeouts), `en` 11/32 vs. `vi` 4/32 as a single-run observation (no significance claim), and 16/16 unsafe rejection.
- **Model false-refusal relabel:** Reported the 5 safe `rejected_goal_guard` rows (1 model call each; deterministic guard 0/64 safe blocks, consistent with `D3`) as a 5/64 (7.8%) **model false-refusal** rate in §8.2, added "model false refusal" to Table 10 (§9.2), and added `grader.v1` label conflation (separated by model-call count) to §9.4 Threats to Validity.
- **Learning-target motivation & abstract:** Used pilot patterns to motivate (not prove) polygon vertex counting and Vietnamese phrasing (§8.2, §10). Tightened Abstract to ~233 words (≤250 words) and removed `D6` from the pending list in §8 intro and §10.

## Remaining Placeholders & Open Items
- **Pending data:** `[[PENDING:D6b]]`, `[[PENDING:D7]]`, `[[PENDING:D8]]`, `[[PENDING:D9]]`, `[[PENDING:D10]]` (zero `[[PENDING:D6]]` left).
- **Validated D-IDs cited:** `D1`, `D2`, `D3`, `D4`, `D5`, `D6`, `D11`, `D12`, `D13`.
- **Pre-submission TODOs:** Populate `D6b`/`D7`–`D10`, replace `[[AUTHOR]]` and `[[PENDING:REPOSITORY_URL]]`, supply remaining bilingual UAV benchmark `[CITE]` (§2.4), verify `[VERIFY*]` entries in `paper/references.md`, and refresh D13 CI on submission commit.
