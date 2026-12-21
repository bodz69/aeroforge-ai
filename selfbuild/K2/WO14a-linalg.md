# WO14a — Strict typing for invert

Edit only `src/aeroforge/core/fc/linalg.py`. Keep the existing
`invert(matrix: list[list[float]]) -> list[list[float]]` exactly equivalent.
Only local variable renaming is authorized. No new code, annotations, suppressions,
formatting, algorithm or documentation changes. Return the complete file including its last line.

Mypy infers row as list[float] in the scale and augmentation loops, but the pivot search
and inverse extraction loops use row as an int. Resolve that name conflict consistently
in all affected references. The column variable is already correct.
Example input [[2.0]] still returns [[0.5]] and [[0.0]] still raises ValueError.

## Acceptance
- tests/unit/test_core_fc_invert.py passes.
- Ruff and mypy --strict report no errors in linalg.py.
