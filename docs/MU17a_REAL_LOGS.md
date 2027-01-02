# MU17a · Reading real PX4 logs

Development only, for non-commercial research. Source is Beihang University's
[RflyMAD, arXiv 2311.11340](https://arxiv.org/abs/2311.11340). Of 493 flights,
350 were available in the two open splits. No live registration or model run.
Keep logs, examples, pilot outputs and error listings outside the repository.

V1 first answers on dev scored 49/137 strict and 67/137 by label, with 3/15 false alarms and 40/61 visible strict. See [MU20](MU20_REAL_LOGS.md).

## Method fixed on 213 train flights

The model and the offline solver get the same six integer peaks. Each row covers
four seconds, starting at second 12 to omit spin-up and early climb. Use only
seconds marked airborne by the land detector. Widen bins uniformly if necessary
to stay within 90 rows, keep the partial tail and omit empty bins. Missing
measurements have a dash. Sustained measurements use consecutive seconds even
across bin boundaries, assigned to the first second. A peak is rounded once,
after aggregation. No threshold, fault metadata or case identifier enters the table.

The sensor checks follow the innovation and vibration diagnostics in the
[PX4 ECL/EKF guide](https://docs.px4.io/main/en/advanced_config/tuning_the_ecl_ekf.html)
and the compass and mechanical checks in ArduPilot's
[Diagnosing problems using logs](https://ardupilot.org/copter/docs/common-diagnosing-problems-using-logs.html).
An innovation measures disagreement between prediction and observation. The
following thresholds, compensation coefficients and delays are empirical choices
for these reductions. They are unsuitable for flight control.

| Column | Limit | Interpretation of an excess |
|---|---:|---|
| position | 5 m | GPS. A fix jumps away from the predicted position. Take the larger absolute north/east innovation. |
| height | 10 m | BAROMETER. A pressure change causes an implausible altitude error. Use absolute barometric innovation. |
| field | 60 mG | MAGNETOMETER. Rotation alone preserves field strength. Take the largest of within-second norm SD and absolute field innovations on the three axes. |
| down | 60 cm/s | ACCELEROMETER. A vertical specific force error integrates into velocity. Use the smaller absolute down velocity innovation over two seconds. |
| horizontal | 22 cm/s | GYROSCOPE. Tilt drift projects gravity horizontally. Use the smallest horizontal velocity innovation magnitude over three seconds. This indirect sign has other causes. |
| drive | 1410 µs | MOTOR. The mixer demands more from a weak motor. Take the largest mean command, correcting for voltage sag, load and speed. |

As in ArduPilot's [thrust loss guide](https://ardupilot.org/copter/docs/common-thrust-loss-and-yaw-imbalance.html),
a high command is evidence of demand, not a measurement of delivered thrust.
For drive, subtract 15 µs per volt below 24 V, 20 µs per m/s² of upward
specific force above 9.81 and 4 µs per m/s of horizontal speed. The signs and
magnitudes were checked against training manoeuvres. The first broken window
wins, with ties resolved in table order. Use its midpoint rounded down and
subtract two seconds for gyro drift. The grader compares to the original
fractional start, including on ramps. NO_FAULT requires null time.

## Offline visibility benchmark

Counts are correct labels and, of those, correct to within three seconds.
For clean flights strict means the correct label and null time. This estimates
what a reader following this method can recover. It is not a mathematical bound.

| Injection | Train n | Label | Strict | Dev n | Label | Strict |
|---|---:|---:|---:|---:|---:|---:|
| MOTOR | 121 | 113 | 64 | 79 | 71 | 38 |
| GPS | 13 | 13 | 13 | 9 | 6 | 6 |
| ACCELEROMETER | 15 | 9 | 9 | 6 | 4 | 4 |
| GYROSCOPE | 15 | 8 | 6 | 9 | 3 | 3 |
| BAROMETER | 17 | 17 | 17 | 10 | 9 | 9 |
| MAGNETOMETER | 13 | 10 | 10 | 9 | 7 | 5 |
| NO_FAULT | 19 | 19 | 19 | 15 | 15 | 15 |
| All | 213 | 189 | 138 | 137 | 115 | 80 |
| Proposed subset | 88 | 88 | 88 | 61 | 58 | 56 |

False alarms were 0/19 and 0/15. No gyro scale change or accelerometer noise
injection was timed correctly in either split. Small single-axis magnetic
changes can disappear in normal variation. Motor ramps were timed on only
11/49 and 6/35 flights, versus 38/41 and 27/32 for single steps. A high
command can lag the first tiny loss by many seconds. Some GPS injections
also left too little horizontal evidence. Small groups make rates uncertain.

For a secondary test, retain every clean flight and use only the following
injection rules from train. Apply them unchanged to dev. Use control_last
parameters after ID and mode, in native injection units. No detector or model
output enters selection. Keep the original strict grader.

* MOTOR mode 1, single step (full equals start), any of four factors at most 0.85.
* GPS mode 4, either absolute horizontal offset at least 5, or mode 3, either horizontal noise parameter at least 50.
* BAROMETER mode 4, absolute scale change at least 0.002, or mode 3, noise at least 10.
* ACCELEROMETER mode 4, absolute Z scale change at least 0.05.
* MAGNETOMETER mode 4, absolute Z scale change at least 0.20, or mode 3, any axis noise at least 0.15.
* Omit gyros from this secondary test. The proxy is too indirect.

## Reproduction

From the checkout with its virtual environment active, run the offline steps.
The examples command builds a private role with one short, strictly correct
train example per label. The detector scores all rows including those examples.
The MU8 estimate gives longest prompts of 7,391 train and 7,534 dev tokens,
plus 8,192 output, under 32,768. The longest tables have 60 and 68 windows.

```sh
export PYTHONPATH=src
data=~/aeroforge-ops/external/rflymad
work=$(mktemp -d)
echo "$work"
python scripts/real_logs.py examples "$data/train" "$work/role.txt"
python scripts/real_logs.py detect "$data/train" "$work/role.txt"
python scripts/real_logs.py detect "$data/dev" "$work/role.txt"
```

Only the lead runs the next pilot. Reuse the same paths to resume. The pilot
skips verbatim role examples, uses precise_qwen35 once per remaining row
and writes one atomic record per attempt, including provider errors.
A changed protocol needs a new directory. Score reads completed records
offline. Each miss prints an opaque ID, expected and reported label and time,
and the reason. Provider errors count as misses.

```sh
python scripts/real_logs.py run "$data/dev" "$work/role.txt" "$work/pilot"
python scripts/real_logs.py score "$data/dev" "$work/role.txt" "$work/pilot"
```
