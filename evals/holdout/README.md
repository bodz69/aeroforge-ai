# Reviewer holdout

A different producer from the author of the dev set must write the holdout cases, deterministic checks, and expected labels. Keep the cases and labels private until the review profile is frozen. Record the case author and profile revision for each holdout run.

Score reviewer verdicts against the seeded labels. A false PASS is an approval of a defective patch. A false FAIL is a rejection of a clean patch. Report both counts with their denominators.

The dev set contains five defective and five clean patches. Run it from the repository root with `python -m evals.runners.review_eval --profile fake`. The scripted provider checks the evaluation pipeline and its counters. Real-model holdout evaluation is pending.
