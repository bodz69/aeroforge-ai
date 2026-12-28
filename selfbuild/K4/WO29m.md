# WO29m — Correct one comment
Only edit src/aeroforge/core/fc/level.py. The comment about residual in the docstring is wrong: it swaps north and east. The code is right and stays.
Replace that line of the docstring with:
        residual: The speed error in m/s (residual[0] is north, residual[1] is east).
## Acceptance
- tests/selfbuild/test_wo29m.py and lint pass.
