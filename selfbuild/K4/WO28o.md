# WO28o — Way home with a margin
Only edit src/aeroforge/core/fc/way_home.py. Add one more parameter at the end of way_home: margin: float = 1.0
In the call of path_clear give margin as one more argument at the end. Add margin to the Args of the docstring. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28o.py and lint pass.
