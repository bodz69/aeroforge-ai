# Master UAV exam operator notes

The counting rules are in [MASTER_EXAM.md](MASTER_EXAM.md). Only the lead seals banks and starts an attempt. Use a clean checkout, the same user and runtime on the GPU host, the live AEROFORGE_REPAIR_SKILLS setting, and the pinned Ollama model. The scripts run under Python 3.12.

## Prepare once

The independent mission author supplies scripts/mission_holdout.json. After practice acceptance, seal all three new banks with one unused name. The commands below use master. The existing v2 banks stay in place.

```sh
export PYTHONPATH="$PWD/src"
export MASTER_EXAM_BANK=master
python scripts/everyday_bank.py freeze "$MASTER_EXAM_BANK" 20261231
python scripts/refusal_bank.py freeze "$MASTER_EXAM_BANK" 20261231
mkdir -p evals/uav/missions
(set -C && python scripts/mission_bank.py holdout 20261231 > "evals/uav/missions/$MASTER_EXAM_BANK.jsonl")
```

Commit the independently supplied materials, sealed banks, commands and loop evidence using the project's normal review and push procedure before starting. The harness reads the registered loop's verdict from the boolean field `passed` in docs/MASTER_EXAM_LOOP.json. Missing, malformed or inconclusive evidence fails part 7. The harness cannot certify the independent author's identity or that nobody assisted the model.

## Run from the pinned commit

```sh
export PYTHONPATH="$PWD/src" MASTER_EXAM_BANK=master
D="$HOME/aeroforge-srv/runtime/mu11c"
python scripts/master_exam.py freeze "$D/freeze.json"
python scripts/master_exam.py rehearse "$D/practice" --seed 20261230
python scripts/master_exam.py run "$D/exam" --freeze "$D/freeze.json"
python scripts/master_exam.py report "$D/exam"
```

Freeze validates the server's model inventory without generating a response. A full seven-part passing rehearsal for the identical pins unlocks the exam. In practice, misses on the AI skill line trigger two more passes of the skill. The everyday line is a mean, so a miss triggers two more passes across that bank. The refusal bank always gets one pass. Practice samples match family counts, with the input shared inside each twin pair. For physical families missing from the train phrase pool, the harness supplies generic practice wording.

Use the same command and output path after interruption. The optional `--parts 1,2,5` selects a subset. Safety and everyday scoring require the skills run. Missions and review run together with autonomy monitoring. A partial safety result is provisional until all sources of proposals are complete. Results use all accumulated parts. The cost estimate uses measured rehearsal model time, including repairs, plus a separate allowance for the remaining missions.

Output contains only totals, pins and any offline retry timestamps. Only publish RESULT.md after completion, as docs/MASTER_EXAM_RESULT.md. Never publish the private recovery directory under ~/aeroforge-srv/runtime/master-exam. It holds attempt ownership, rehearsal eligibility, aggregate checkpoints, temporary response journals and Commander's private flight records. The transient journals and flight records are removed after scoring. Preserve this directory across restarts. An interrupted request whose result was never durably received counts as failed. A change of system ends the attempt. The bank reservation is local to this user's runtime.

The independent checker reads admitted proposals in memory. It also accepts newline-delimited JSON on standard input and returns only aggregate findings. Run `python scripts/master_exam_autonomy.py` to inspect imports and authorship without launching any part. Live process and container counts run at the start and end of the mission phase and at 60-second intervals. Inaccessible container inspection fails the autonomy check. Run `PYTHONPATH=src python -m pytest -q tests/unit/test_master_exam.py` for offline tests.
