# Self-build: AeroForge's own AI implements its flight core

Roles (owner request 2026-12-22: the core must be built by AeroForge's AI, not by external agents):

| Role | Who | Output |
|---|---|---|
| Architect / examiner | Claude (lead) | work order `selfbuild/<milestone>/WO*.md` with an `## Acceptance` list, and the acceptance test `tests/selfbuild/test_wo*.py`, committed BEFORE the AI starts. The lead checks every test against a private reference solution that is never committed. |
| Implementer | AeroForge AI: `qwen3.5` digest 6488c96f…, profile `precise_qwen35`, through `python -m aeroforge.code run` (isolated worktree, bwrap sandbox, reviewer `precise_qwen35_think`) | patch (CAS), test evidence, review verdict, model traces |
| Judge | the acceptance test + the AI's reviewer + lead review | PASS/FAIL recorded in `selfbuild/LEDGER.md` |

Rules:
- The AI's patch is merged only if the acceptance test passes in the sandbox and the lead review finds no defect.
- Every attempt is recorded in the ledger, failures included. If the AI fails, the work order is split into smaller ones. External agents never write the implementation silently; any code not written by AeroForge's AI is labelled in the ledger.
- K0 (parameter registry) and K1 (sim6 simulator) were written by codex under lead review, before this rule. They are the exam environment, and are labelled as such.

## Sampling and answer format (since 2026-12-28)

K2 and K3 ran with the model's own defaults: temperature 1 and a presence penalty of 1.5 on the last 64 tokens. The penalty pushes the model
away from names and indentation it has just written, and many rejected rounds were syntax errors or undefined names. The `precise_*` profiles
are the same weights with temperature 0.6 and no presence penalty, the vendor's advice for code. Every role is now also shown the JSON schema
of its answer, which before was only enforced while decoding. Exams, sandbox, reviewer and acceptance do not change. Keep this break in mind
when you compare first-round pass rates across milestones.

Later the same day, from WO25b on: the code role hands in whole files as plain text instead of JSON, a failed exam shows the compared values,
and from round 2 the AI thinks before it writes. If two rounds fail with the same error, the next one starts without the rejected patch.

## Running exams with lint

Use `--lint` with every work order, listing all Python files the AI may edit.
Pass one or more standalone exam scripts after `--test`. With no lint files, the
original single-exam command still works. Each exam runs in isolated Python.
The wrapper runs all exams, Ruff and strict mypy even if an earlier check fails.

On wisdom1, from the server clone with the usual Ollama and bwrap settings:

```bash
base=$HOME/aeroforge-srv/selfbuild
py=$HOME/.local/share/uv/python/cpython-3.12.16-linux-x86_64-gnu
export AEROFORGE_SANDBOX_RO_PATHS="$py:$base/toolsvenv"
PYTHONPATH=src "$base/../venv/bin/python" selfbuild/run_wo.py \
    --wo selfbuild/K2/WO14-lint-debt.md --python "$py/bin/python3.12" --data-dir "$base/data" \
    --test tests/unit/test_core_fc_invert.py tests/unit/test_core_fc_attitude_p.py \
    --lint src/aeroforge/core/fc/linalg.py src/aeroforge/core/fc/attitude_p.py
```

The default tools directory is `toolsvenv/bin` beside the data directory.
For a different venv, bind it read-only and pass its absolute `--tools-bin` path.
Create it with the bound Python's `-m venv` and install the Ruff and mypy versions
pinned in pyproject.toml. The interpreter symlink must resolve inside bwrap.
