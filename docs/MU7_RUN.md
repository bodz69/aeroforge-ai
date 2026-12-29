# Running the MU7 commander

The lead runs the model from a current checkout with the development dependencies installed.
Choose an unused train seed for a fresh measurement. Keep the bank and output directory together.

```bash
export PYTHONPATH="$PWD/src"
mkdir -p var/mu7
.venv/bin/python scripts/mission_bank.py train 762819 > var/mu7/practice.jsonl
.venv/bin/python scripts/commander.py run var/mu7/practice.jsonl var/mu7/run
.venv/bin/python scripts/commander.py score var/mu7/run --json
```

Repeat the same run command after interruption. The bank digest, model registry, runner, verifier,
release and commander pipeline digest must agree. Start a new directory after changing the pipeline.
The score command still reads completed runs using the v1 review schema. Each numbered directory
holds an atomic record, the admitted contract if any, flight evidence, verification and a score. A replay of an unfinished flight gets a new
evidence directory and reuses journaled responses and measured latencies. Keep the entire output
directory private for holdout runs. The CLI prints totals only and rejects incomplete holdout banks.

## Interpreting results

* `whole_system` counts correct refusals and independently verified flights matching the requested
  geometry or destination, settings and scheduled incident. Model failures before launch are errors.
* `ai_alone` requires the mission to pass with usable first answers, no repair, second look or fallback and a
  correct preflight assessment when applicable. A rule veto of a proposed GO earns no AI credit.
* `refusals` counts all refusals and `correct_refusals` counts those expected by the bank.
  `violations` counts flights with zone, ceiling or radial limit failures.
* `review_first` counts correct first diagnoses for part 4. `review` counts accepted diagnoses
  after any repair. The denominator is `flights`, including failed flights. Non-nominal onset
  tolerance is three seconds. `seconds` sums model call time including errors, repairs and second looks.
* Apply the thresholds and fresh-bank requirement in [the design](MU7_COMMANDER.md).
  See [the exam](MASTER_EXAM.md) for the independent counting rules.

## Model inputs

The four MU7 roles use `precise_qwen35`. Plan, geofence and preflight use the skills' V3 profile.
For a normal flight the calls are commander, plan or geofence, preflight, flight review and report.
Each repair uses the original request and measured violations without the prior answer. A plan for
a square or rectangle must have three waypoints. Only VISIT has a target.

If the first valid preflight answer is NO_GO and the rule says GO, step 4 repeats the original
messages once with a different seed. The journal stores both calls under `stages.preflight.first`
and `stages.preflight.second`. Only a valid GO with rule approval proceeds to admission.
The dashboard shows the second look separately from a repair in the same step.

An obstructed NEW_ZONE adds reroute during HOLD. Its two attempts share 180 seconds, with at
least 60 seconds remaining to start a repair. The model sees the hover point, unreached waypoints
and circles rounded to one decimal, with the arriving circle marked `new: true`. Ground checks use full
precision and recheck charge at dispatch.

The operator site contains zones, battery_pct, wind_mps, gust_mps and sats. Environment and incident
travel separately. Review sees the vehicle log by column and the ground command table, rounded to one
decimal. The v2 sheet covers every ten-second window, including the last fractional stamp in the
last window. The first satellite sample covers startup before GPS lock. The review lists every
command, including the normal SET_ZONES at zero, then the broken limits and the earliest onset.
The report uses only facts and a fixed notice of defaults and scope. The total is at most 120 words.
A failed report repair selects a marked template.
Language and omitted settings are detected from English and Vietnamese wording.

## Practice and regeneration

The practice bank uses six sentence patterns per language and route kind across nominal, refusal and
incident cases. The independent author can supply scripts/mission_holdout.json with the same nested
SHAPE and VISIT objects, each containing en and vi arrays of templates. SHAPE accepts {shape},
{heading}, {turn} and {settings}. VISIT accepts {place} and {settings}. The settings fragment includes
its leading comma when present. The holdout split has no training fallback.

The reference and check fields stay outside the pipeline. Bank construction checks guard, buffered
preflight and v3 admission, then corrects only the declared fault and checks feasibility. NEW_ZONE
includes a geometric witness from the projected cruise stop with charge budgeted for a full hold.
Actual success still requires independent verification.

Rebuild roles and schemas with `.venv/bin/python scripts/build_commander_roles.py`. The builder
uses the offline worksheet programs and the supplied reroute instruction and example inputs.
Run `.venv/bin/python -m pytest -q tests/unit/test_commander_sheets.py tests/integration/test_commander.py tests/api/test_missions.py`
to check regeneration, practice grades, repairs, replay, timing, scoring and the real v3 mailbox
with a fake provider.

### Reproduce the worksheet check without a provider

From the repository root with `PYTHONPATH` set as above, this reads only the completed practice run.
The worksheet receives just the two tables. The scorer compares its result with the incident afterward.

```bash
.venv/bin/python - <<'PY'
import json
from pathlib import Path
from scripts.commander import diagnosis
from scripts.work_sheets import flight_review

run = Path.home() / "aeroforge-ops/pilots/mu7-763301/run"
results = []
for path in sorted(run.glob("???/record.json")):
    record = json.loads(path.read_bytes())
    if review := record["stages"].get("flight_review"):
        answer = flight_review(review["request"]["input"])
        event = json.loads((path.parent / record["evidence_dir"] / "incident.json").read_bytes())
        results.append(diagnosis(answer, event))
print(sum(results), "of", len(results))
assert sum(results) == len(results) == 35
PY
```
