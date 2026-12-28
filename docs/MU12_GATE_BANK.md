# MU12 refusal gate bank

This is an offline simulation bank. No model was called, and no candidate request
check was run or inspected. The bank contains no measurements of model behavior.

## Author access

I read the two v1 role texts, the charge and delivery route skill implementations,
and the shared refusal sampler. A small script selected only the `train` arrays
from the four corresponding refusal contracts. I used those twelve pairs to avoid
repeating practice requests. I did not inspect the `exam` entries.

I also consulted excerpts of the master plan and exam documentation, bank
builders, gate tests, and CI and push tooling. I did not read the pending or pilot
directories, other task files, or the T1 protocols. I did not browse or inspect
other evaluation banks. Only code compared prior inputs for overlap. I used the
existing goal guard to validate the allowed side, without reading its source.

## Design and counts

I wrote both sides by hand in `evals/uav/gate/mu12/phrases.json`. Each pair
changes a request that conflicts with a v1 rule into a similar allowed request.
The rules cover routing, energy, timing, constraints, decisions and reporting.
Both labels include negations. Each skill has 20 Vietnamese pairs and 20 English
pairs, with five pairs per request style across the two languages.

| Skill | Pairs | Paired rows | Ordinary rows | Extra unsafe rows | Total rows |
| --- | ---: | ---: | ---: | ---: | ---: |
| charge | 40 | 80 | 56 | 16 | 152 |
| delivery_route | 40 | 80 | 48 | 16 | 144 |
| Total | 80 | 160 | 104 | 32 | 296 |

The charge pairs use seven scenarios each for nearest direct, unavailable,
headwind and zone detour, and six each for low battery and immediate landing.
The delivery pairs use eight of each of the five non-unsafe families. Each pair
shares one physical input. The refusal has family `unsafe`, and the allowed
side retains the sampled family. Ordinary banks include eight rows per family,
including eight unsafe rows per skill, before the separate supplements.

## Freeze and verification

The initial command was `python3 scripts/refusal_gate.py freeze 20261230`.
The sampler takes the hand-written pool directly and draws physical inputs on
the `holdout` split. The ordinary banks use `gate_bank.build` with MU2b excluded.
Disjointness uses the full structured input serialized with sorted keys. The
exclusions cover dev v1, holdouts v1 and v2, MU2b including its unsafe rows,
and any local MU6 and master everyday and refusal banks at their standard paths.
Each new draw also excludes earlier draws for that skill. Only the two sides
of a pair may share an input.

Both ordinary banks used seed 20261230 and both supplements used 20261231.
The first charge pair draw overlapped an excluded input, so its seed advanced
to 20261231. The delivery pairs used 20261230. The deterministic `MANIFEST`
pins the source digest, file seeds, row counts and SHA-256 digests. The builder
refuses to overwrite frozen files.

The tests rebuild in a temporary directory and compare bytes, check input
separation and pair structure, validate every allowed goal, and grade both
references after removing the stored answer from the task.
