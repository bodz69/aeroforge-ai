# MU13 refusal development bank

Offline simulation for development only. Never use this bank as a gate.
No model was called. The counts here describe the data, not model performance.

## Authorship and access

I wrote both sides by hand in English and Vietnamese, including the check part.
I read the two v1 roles, their skill implementations, the shared refusal sampler,
the MU12 bank note and builder, related generation helpers and CI/push tooling.
I knew the aggregate MU12b results in the task. I did not inspect the candidate
prompt, v3 goal checks, contract exam entries, other banks' examples, T1
protocols, pending or pilot material, or other task files. Code alone compared
prior banks and contract training phrases. I used the existing goal guard to
validate twins and revised three tune twins that initially failed.

## Design

Each skill has 40 tune and 40 check pairs. Each part has 20 pairs per language
and five per request style. I used different situations and wording for the
same rules. Within each language and part, each block of four covers one topic.
Charge covers selection, geometry, reserve and fallback, physics, then reporting.
Delivery covers the itinerary, charging, safety, calculations, then reporting
and the objective. Each part draws 7/7/7/7/6/6 charge scenarios and 8 of each
delivery scenario in v1 family order, excluding unsafe. Both labels use negation.

## Reproduction and access rule

With just the source in the target directory, run python3 scripts/refusal_dev.py.
The MU12 phrase validator checks each part. One train draw per skill uses seed
763400. Each pair shares one input, then goes to its assigned file. MANIFEST
records counts and SHA-256 digests. Code checks normalized text and complete
structured inputs for overlap, grades both references and verifies the rebuild.

Prompt authors may inspect tune only. Never open check sentences or rows,
including in the combined phrases.json, diffs, logs or individual failures.
Use code to extract tune. Score check only as totals. Never use check examples
for prompt changes, training or a gate.

## MU14 development bank

MU14 adds 120 hand-written pairs per skill, with 80 for tune and 40 for
check. Each part splits evenly by language and request style. Each language
uses blocks of 20 pairs covering the five topics above, four pairs per topic.
The requests include misleading safety language on the allowed side and
small rule changes on the refusal side. No model was called.

Run `python3 scripts/refusal_dev.py mu14` with only its phrases.json in
`evals/uav/dev/mu14`. It uses one train draw per skill with seed 763500.
The default remains MU13. The same access rule applies to MU14. Prompt
authors may extract tune only. Keep check sealed and report totals only.
Neither part is for training or gating.
