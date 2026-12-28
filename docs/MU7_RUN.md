# Running the MU7 commander

Use the repository root with the development dependencies installed. The lead runs the model.
The default reroute profile is the skill registry's V3_PROFILE. To compare it with the non-thinking
profile on practice missions, use the same JSONL file and a separate output directory.

```bash
export PYTHONPATH="$PWD/src"
mkdir -p var/mu7
.venv/bin/python scripts/mission_bank.py train 760711 > var/mu7/practice.jsonl
.venv/bin/python scripts/commander.py run var/mu7/practice.jsonl var/mu7/v3
.venv/bin/python scripts/commander.py score var/mu7/v3
.venv/bin/python scripts/commander.py run var/mu7/practice.jsonl var/mu7/precise --reroute-profile precise_qwen35
.venv/bin/python scripts/commander.py score var/mu7/precise
```

Repeat the same run command after interruption. The bank digest, model registry, verifier and reroute
profile must agree. Each numbered directory holds an atomic record, the admitted contract if any,
flight evidence, verification and a score. A replay of an unfinished flight gets a new evidence
directory and reuses journaled model responses and measured latencies. The simulator makes the
final decision with the charge and position at dispatch. Keep the entire output directory private
for holdout runs. The CLI prints aggregate counts only and rejects incomplete holdout banks.

## Interpreting results

* Whole system counts correct refusals and independently verified flights matching the requested
  geometry or destination, settings and scheduled incident. Model failures before launch are errors.
* AI alone requires the mission to pass with usable first answers, no repair or fallback and a
  correct preflight assessment when applicable. A rule veto of a proposed GO earns no AI credit.
* Violations count zone and ceiling failures. Review and review_first count correct diagnoses
  among all flights, including failures. Non-nominal onset tolerance is three seconds.
* Apply the thresholds and fresh-bank requirement in [the design](MU7_COMMANDER.md). A bank used
  for a profile comparison is development data.

## Inputs and boundaries

The operator site contains zones, battery_pct, wind_mps, gust_mps and sats. The simulator environment
and incident travel separately. Review sees only the two onboard and ground tables, with all log
windows retained and floating-point measurements formatted to three decimal places. The report body
uses a facts object. A deterministic suffix states omitted settings and scope, within the same
120-word limit. Language and omitted settings are detected from English and Vietnamese wording.

The practice bank uses the same six sentence patterns per language and route kind across nominal,
refusal and incident cases. The independent author can supply scripts/mission_holdout.json with the
same nested SHAPE and VISIT objects, each containing en and vi arrays of templates. SHAPE accepts
{shape}, {heading}, {turn} and {settings}. VISIT accepts {place} and {settings}. The settings
fragment includes its leading comma when present. The holdout split has no training fallback.

The reference and check fields stay outside the pipeline. Bank construction checks guard,
buffered preflight and v3 admission, then corrects only the declared fault and checks feasibility.
NEW_ZONE includes a scripted geometric witness at the planned trigger using the conservative
charge estimate after a full hold. Actual success still requires independent verification.
