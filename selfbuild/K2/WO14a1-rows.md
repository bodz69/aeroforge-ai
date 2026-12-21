# WO14a1 — Disambiguate the list-valued local in invert

Edit only `src/aeroforge/core/fc/linalg.py`. This is a rename-only task in
`invert(matrix: list[list[float]]) -> list[list[float]]`.

Scope is lines 31–50 only, before Gauss-Jordan elimination. In that region the
local name row represents a list of floats in two loops (scale calculation and
augmentation). Give this list-valued variable a distinct name in both loops
and all their uses. The later integer index must retain its original name.
Keep every other line exactly as given. Do not edit the pivot search or extraction.
No suppressions, new logic or formatting changes.

Example for [[2.0]] the first row is [2.0], scale is 2.0, and inverse is [[0.5]].

## Acceptance
- tests/unit/test_core_fc_invert.py passes unchanged.
- Ruff and mypy --strict pass on linalg.py.
