# MU20 · Real flight logs as percentages of limits

For non-commercial RflyMAD research. Keep logs, roles and recordings private.
Dev has now been read twice. Any gain there is development evidence only.

## Recorded readings on 137 dev flights

| Reading | Strict | Label | False alarms | Visible strict |
|---|---:|---:|---:|---:|
| [v1](MU17a_REAL_LOGS.md) first | 49 | 67 | 3/15 | 40/61 |
| [v2](MU18_REAL_LOGS.md) first | 48 | 69 | 2/15 | 40/61 |
| v2 after one repair where flagged | 53 | 76 | 2/15 | 44/61 |
| Rule detector | 80 | 115 | 0/15 | 56/61 |

For strict passes, v1 alone won 14 pairs and v2 alone 13 (two-sided exact
McNemar p=1). Against repaired v2 the counts were 10 and 14 (p=0.5413).
The solver passed 33 flights that v2 missed on its first answer. Of these,
31 had a wrong mark, one only a wrong conclusion and one only a wrong time.

Of 21,294 v2 first-answer cells, 2 were miscopied, 4 missing and 638 wrongly
marked. Comparing with a remembered limit was the main difficulty. Drive
(limit 1410) accounted for 492 wrong marks. Of 759 peaks over, 473 got `ok`.
Of 2,790 at or below, 19 got `OVER`. In 305 of these 492 errors the peak was
more than 5% from the limit. Other breaches marked `ok` were position 39/59, horizontal
28/50, height 12/69, field 10/70 and down 2/25.

## Worksheet v3

Keep the windows, limits, split and grader. The percent is unit conversion
only, rounded up from 100 × integer peak / limit. The input gives no marks
or hints. The model copies both numbers, then marks each cell itself, as in
`56-59:1688=120% OVER`. Use `OVER` from 101%, `ok` through 100% and `missing`
for a dash. Broken entries, evidence, label and time still use raw values
and limits. Select eight train examples as in v2, taking the shortest correct
motor example showing a 1–3% breach and 97–100% peaks marked `ok`.
Check copies, marks and conclusions. Give no corrected values in the single
repair request. Keep the first answer on repair failure.

All 350 open solver answers passed the check. Strict stayed at 138/213 train
and 80/137 dev. MU8 estimated longest prompts of 21,843 train and 22,497 dev,
plus 8,192 reserved output within 32,768. No windows were dropped.

## Offline commands with the virtual environment active
```sh
export PYTHONPATH="$PWD/src"
data=~/aeroforge-ops/external/rflymad
p=~/aeroforge-ops/pilots
work=$(mktemp -d)
python scripts/real_logs.py examples "$data/train" "$work/role" --sheet v3
python scripts/real_logs.py detect "$data/train" "$work/role" --sheet v3
python scripts/real_logs.py detect "$data/dev" "$work/role" --sheet v3
python scripts/real_logs.py score "$data/dev" "$p/real1/role.txt" "$p/real1/pilot" --compare v2 "$p/real2/role" "$p/real2/pilot"
```

Only the lead runs the next pilot. Score reads both recordings offline.

```sh
python scripts/real_logs.py run "$data/dev" "$work/role" "$work/pilot" --sheet v3
python scripts/real_logs.py score "$data/dev" "$p/real2/role" "$p/real2/pilot" --sheet v2 --compare v3 "$work/role" "$work/pilot"
```
