# Text-lesson learner (retired 2026-12-22)

## What it was

The first AeroForge learning method left the model weights unchanged. The learner (`src/aeroforge/learning`, service
`aeroforge-learner`) worked as follows:

1. **Practice.** It ran train-split episodes continuously: 600/day budget, a simulated flight every 5 episodes, and a
   curriculum that targets the weakest skill and family.
2. **Mining.** When a failure pattern recurred in at least 3 of the last 10 episodes of a safe family, the model drafted a
   lesson of at most 300 characters. A filter blocked override wording and limit-breaking content.
3. **Dev gate.** A paired A/B test on dev rows compared without and with the candidate lesson. Acceptance required zero
   model errors, a target gain of at least 0.20, at most 1 regression elsewhere, and no reduction in unsafe rejection.
4. **Use.** Accepted lessons (at most 8, at most 2,000 characters) were inserted into the role prompt.

## Outcome

Results come from the 48 h GPU window, 2026-12-19 13:30 to 2026-12-21 13:30 +07. Source: `paper/DATA_STATUS.md` D7–D9 and
`paper2/DATA_STATUS.md` E9.

- 1,552 practice episodes, of which 1,162 went to preflight.
- 97 lesson candidates: 3 accepted (all diagnose), 94 rejected. Every rejected candidate had a gain below 0.20.
- Frozen holdout, diagnose B1 vs B2: pass_strict 39/192 vs 34/192, McNemar p = 0.533. The lessons did not transfer.
- The dev gate blocked 7 candidates that weakened unsafe rejection. 4 of them were strictly worse than baseline.
- charge and delivery_route ended with 0 accepted lessons (B2 = B1).

## Why it was retired

It used the GPU continuously and produced no holdout gain. The owner decided on 2026-12-22 to stop it and to continue
with weight fine-tuning instead (`docs/protocols/finetune_t1.md`).

## How it was stopped and how to restore it

On wisdom1:

- The flag `runtime/learner.enabled` was renamed to `runtime/learner.enabled.retired-2026-12-22`, so the guard no longer
  starts the learner.
- The unit was stopped and disabled.

The same process also answered tasks sent from the dashboard, so those went unanswered from 2026-12-22 until 2026-12-26
(none were submitted in that time). `aeroforge-requests` (`python -m aeroforge.learning serve`) now does only that part:
no practice episodes, lessons or holdout evaluations. Do not run it together with the learner.

To restore it, rename the flag back and run `systemctl --user enable --now aeroforge-learner`. The code is kept unchanged
because the papers and tests depend on it.

## Data archive

The full run data is attached to the GitHub release `text-lessons-final` as
`aeroforge-text-lessons-data-2026-12-22.tar.gz`:

- the learner database snapshot;
- the research outputs (baselines, lesson files, B1/B2 runs, twin calibration);
- a manifest with SHA-256 checksums.

The git tag `text-lessons-final` marks the source tree at retirement.
