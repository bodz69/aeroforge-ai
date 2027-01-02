# MU18 · A second worksheet for real flight logs

For non-commercial research on [RflyMAD, arXiv 2311.11340](https://arxiv.org/abs/2311.11340).
Use the [MU17a](MU17a_REAL_LOGS.md) data, windows, limits, split and grader.
Keep roles and results private. Only the lead runs models.

Each line holds up to six peaks from one column. The model copies the line
and marks each peak immediately, so it can reuse one limit without six
subtractions or a distant verdict. For example, a synthetic line reads
`position 5 12-15:5 ok 16-19:- missing 20-23:6 OVER`.
Its first breach gives `GPS position 6 over 5 in 20-23, second 21`.
Sort the first breaches by span, then by column, before adjusting gyro time.
The first entry in `broken` supplies the evidence, label and time.
Eight train examples include two clean flights, a two-column case where
the later column breaks first, and a first breach in the final third.

With the environment active, build and verify offline.

```sh
export PYTHONPATH="$PWD/src"
data=~/aeroforge-ops/external/rflymad
work=$(mktemp -d)
python scripts/real_logs.py examples "$data/train" "$work/role" --sheet v2
python scripts/real_logs.py detect "$data/train" "$work/role" --sheet v2
python scripts/real_logs.py detect "$data/dev" "$work/role" --sheet v2
```

For paired dev pilots use MU17a's `run` and `score` with separate roles and
directories. Omit `--sheet` for v1. Add `--sheet v2` for the column role.
V2 checks copies, local marks, first breaches and conclusions. It checkpoints
one repair per inconsistent answer and keeps the first on repair failure.
Both scores are reported. Repair feedback supplies no corrected values.
V1 scoring also audits the old arithmetic and summary without calling a model.

Both checks were silent on all 350 solver answers per version. Labels, times,
evidence and ordered breaches matched exactly. Strict scores were 138/213
train and 80/137 dev. Longest estimated prompts were 15,453 and 15,966,
plus 8,192 reserved output. Repairs drop the prior answer if needed to fit.
The v1 audit flagged 36 strict passes and 80 misses among 136 recorded sheets.
One invalid response had no sheet. Exact wording can trigger a repair, and a
consistent sheet can still miss a fault.
V2 dev strict rose from 48/137 to 53/137 after repair, label from 69 to 76 and visible strict from 40/61 to 44/61, with 2/15 false alarms both times. See [MU20](MU20_REAL_LOGS.md).

## Classroom v1 commands

For the [classroom protocol](protocols/classroom_v1.md), set these from the
checkout with its virtual environment active. Use absolute paths because
each command runs in a fresh temporary directory.

```sh
export PYTHONPATH="$PWD/src"
MODEL="python $PWD/scripts/classroom_model.py"
TEACHER="python $PWD/scripts/classroom_teacher.py --command 'codex exec --skip-git-repo-check --ephemeral --sandbox read-only -'"
```

The model adapter uses the Gateway's `AEROFORGE_OLLAMA_URL`, installed profile,
schema and budget, with no repair. The teacher checks the pack's fields,
catalogue, local methods, checkout digest, incumbent and diagnostics before
passing the pack on stdin. Use a trusted command that emits just one proposal
on stdout. Free text remains untrusted. The classroom checks the proposal
and runs the proof. Both commands report failures on stderr and exit nonzero.
