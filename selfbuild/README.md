# Self-build: AeroForge's own AI implements its flight core

Roles (owner request 2026-12-22: the core must be built by AeroForge's AI, not by external agents):

| Role | Who | Output |
|---|---|---|
| Architect / examiner | Claude (lead) | work order `selfbuild/<milestone>/WO*.md` with an `## Acceptance` list, and the acceptance test `tests/selfbuild/test_wo*.py`, committed BEFORE the AI starts. The lead checks every test against a private reference solution that is never committed. |
| Implementer | AeroForge AI: `qwen3.5` digest 6488c96f…, profile `coder_primary`, through `python -m aeroforge.code run` (isolated worktree, bwrap sandbox, reviewer `reviewer_qwen35_think`) | patch (CAS), test evidence, review verdict, model traces |
| Judge | the acceptance test + the AI's reviewer + lead review | PASS/FAIL recorded in `selfbuild/LEDGER.md` |

Rules:
- The AI's patch is merged only if the acceptance test passes in the sandbox and the lead review finds no defect.
- Every attempt is recorded in the ledger, failures included. If the AI fails, the work order is split into smaller ones. External agents never write the implementation silently; any code not written by AeroForge's AI is labelled in the ledger.
- K0 (parameter registry) and K1 (sim6 simulator) were written by codex under lead review, before this rule. They are the exam environment, and are labelled as such.
