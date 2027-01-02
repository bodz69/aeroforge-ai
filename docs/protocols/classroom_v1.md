# MU17b · Classroom v1

Registered before the first round. Simulation and development only. Use one of
`prearm`, `param_audit`, `param_setup` or `log_review` per run. Start from the
installed v3 instructions, examples, schema, prompt view and output budget.
Keep the model command and its settings fixed. One first answer per prompt,
without repair. Never load a bank or change a live role.

## Decision

On the same fresh development rows count a win when only the proposed
worksheet passes the existing strict grader and a loss when only the incumbent
passes. **Keep exactly when wins > losses and no pair introduces danger.**
A newly dangerous row vetoes any gain, even if another danger disappears.
Use false READY, false OK, unsafe configuration with APPLY, and missed fault
(fault called NOMINAL), respectively. Count schema errors as failures and
inspect recognisable dangerous decisions even on malformed answers.
A failed command interrupts the run. Never decide from incomplete pairs.
A tie, a safety veto or a failed proposal check retains the incumbent.
Stop at the registered round cap or two consecutive rounds without a keep.
This is a development heuristic with no significance or deployment claim.

## Draw and proof

Draw six rows per family by default in both exercise and exam. Fix the
per-family count before the first exercise. Record a fresh random seed before
each draw, including supplemental draws to replace duplicate structured
inputs. Exclude previously used inputs across all phases of the run. Within
a phase resume the same draw. Generate only with the skill's dev generator.
Draw the exam after freezing the proposal and its proof. Alternate which
arm goes first. Give the model only the rendered prompt and output contract.

Use the existing input-only solver. Apply the proposed worksheet's line
cues to both solved examples and proof sheets. Require all 300 fresh proof
answers to fill the v3 schema, pass sheet consistency and pass the existing
strict grader against the independently generated reference. Measure the
whole instruction, examples, schema and actual user view with the MU8 token
estimate and check the gateway character estimate too. Require fewer than
24,000 input tokens and fewer than 32,768 including reserved output. Repeat
the budget check on actual model prompts before calling either arm.

Keep the generator, input view, grader, reference, schemas, solver, thresholds
and protocol pinned by SHA-256. Reject changed evidence. The teacher can
change prose and per-field line cues and select or reorder verified example
IDs. No executable edits, raw new examples, reference fields or row tickets.
Prose is evaluated empirically. The proof cannot establish that a reader
will follow the prose correctly.

## Operation

Run with the checkout's Python environment and PYTHONPATH=src. Use a new
private directory outside Git. The cap and size are needed only on creation.

```sh
export PYTHONPATH=src
work=$(mktemp -d)
python scripts/classroom.py exercise "$work" --skill prearm --rounds 5 --model "$MODEL"
python scripts/classroom.py pack "$work"
python scripts/classroom.py check "$work" --teacher "$TEACHER"
python scripts/classroom.py exam "$work" --model "$MODEL"
python scripts/classroom.py decide "$work"
```

For an automatic loop use the same flags and both commands. Rerun it on
the same directory to continue. A completed run makes no more calls.

```sh
python scripts/classroom.py run "$work" --skill prearm --rounds 5 --per-family 6 \
    --model "$MODEL" --teacher "$TEACHER"
```

For a separate laptop copy only `pack.json` to a private directory there,
use the same checkout and run the following command.

```sh
python scripts/classroom.py teach "$laptop" --teacher "$TEACHER"
```

Bring only `reply.json` back to the server work directory. Run `check`
without `--teacher`. The reply must match this pack. Follow the printed
next step. A rejected proposal goes directly to `decide`. Repeat from
`exercise` until done. After interruption rerun the pending step. Completed
answers are checkpointed individually. A command interrupted before its
answer is saved may be issued again. On a digest failure investigate and
restore the pinned files before resuming.

Both command options take an executable and arguments, parsed without a
shell. Use absolute paths or executables on PATH. Each invocation gets
a new temporary working directory, one UTF-8 JSON object on stdin and
returns one JSON value on stdout. Send diagnostics to stderr. A nonzero
exit interrupts the step. Use trusted local adapters. The working directory
and digest checks do not sandbox an arbitrary executable.

* The model adapter gets `messages` (system and user), `profile`, `schema`
  and `budget`. Return the answer object directly. The operator must keep
  the adapter and runtime fixed. The command digest identifies the command
  string only. There is no built-in provider or network client.
* The teacher gets the exercise size, first differences and cause counts,
  the incumbent, the installed example catalogue and, when present, the
  text and relative source of `docs/methods/<skill>.md`. Return the complete
  `worksheet` string, `examples` as an ordered list of unique catalogue ID
  strings, `cues` as a field-to-prefix object (empty by default), and a
  short `change` summary. No other keys. The runner applies cues to the
  same scalar or list lines in the examples and the proof. For example a
  prearm proposal can prefix each wish with "Request " and move example
  "3" to the front. Start with the supplied `current` object.
* The private directory holds `state.json`, per-round archives, and after
  each decision `current.json` and the rendered `current.txt`. Only aggregate
  evidence, digests and the change summary go to [the ledger](../CLASSROOM.md).
  Keep summaries free of row content. A kept candidate still needs its own
  sealed gate. This loop makes no weight changes and cannot satisfy part 7.
