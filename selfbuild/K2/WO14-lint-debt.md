# WO14 — Clear strict mypy debt without changing behavior

Edit only `src/aeroforge/core/fc/linalg.py` and `src/aeroforge/core/fc/attitude_p.py`.
Make the smallest possible edits. Preserve all functions, signatures, calculations, exceptions,
demo behavior, comments and formatting unrelated to the errors. No new suppressions or casts.
Feedback remains sensor-derived only, never simulator truth.

Strict mypy reports five errors in invert around lines 57–61 and 84–85 because a loop variable
has incompatible list and integer roles. In attitude_p.py line 59 it reports an unused type ignore.

## Acceptance
- Both existing tests/unit/test_core_fc_invert.py and tests/unit/test_core_fc_attitude_p.py pass.
- Ruff check and mypy --strict pass on both modules.
