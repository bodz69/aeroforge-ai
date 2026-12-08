# Reviewer holdout

A different producer from the author of the dev set must write the holdout cases, deterministic checks, and expected labels. Keep the cases and labels private until the review profile is frozen. Record the case author and profile revision for each holdout run.

Score reviewer verdicts against the seeded labels. A false PASS is an approval of a defective patch. A false FAIL is a rejection of a clean patch. Report both counts with their denominators.

The dev set contains five defective and five clean patches. Run it from the repository root with `python -m evals.runners.review_eval --profile fake`. The scripted provider checks the evaluation pipeline and its counters.

## Recorded results

[ADR-013](../../ADR/ADR-013-local-model-capacity.md) records the real-model runs from 2026-12-08. The v2 combined run included the v1 cases. The thinking profile's v2 run reported its own denominators.

| Holdout | Profile | False PASS | False FAIL |
| --- | --- | --- | --- |
| v1 | `reviewer_qwen35` | 1/10 | 0/10 |
| v1 | `coder_qwen3_30b` | 0/10 | 0/10 |
| v2 combined | `reviewer_qwen35` | 1/40 | 1/40 |
| v2 combined | `coder_qwen3_30b` | 0/40 | 0/40 |
| v2 | `reviewer_qwen35_think` | 0/30 | 0/30 |

The v1 and v2 reviewers saw deterministic test evidence. In the test-blind
holdout, the visible tests passed for every case and hidden oracle vectors
exposed the seeded defects. ADR-013 records `reviewer_qwen35_think` as the
default reviewer. Invalid output cannot count as PASS.

| Test-blind profile | Missed defects | False reject | Invalid |
| --- | --- | --- | --- |
| `coder_qwen3_30b` | 20/20 | 0/20 | 0/40 |
| `coder_qwen3_30b`, strict per-criterion prompt | 0/20 | 20/20 | 0/40 |
| `reviewer_qwen35`, thinking disabled | 20/20 | 0/20 | 0/40 |
| `reviewer_qwen35_think` | 10/20 | 0–1/20 | 2–4/40 |

The clamp property evaluation (P1, commit `337e5dd`) caught 20/20 seeded
defects and falsely failed 0/20 clean cases on the same test-blind fixtures,
using seed 0 and 500 examples per property. See [Property tests](../../docs/PROPERTY_TESTS.md)
for the reproduction command.
