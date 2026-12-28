# WO28n — Margin around a zone
Only edit src/aeroforge/core/fc/path_clear.py. Add one more parameter at the end of path_clear: margin: float = 1.0
In the comparison with leg_distance the fixed number 1.0 becomes margin. Add margin to the Args of the docstring. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28n.py and lint pass.
