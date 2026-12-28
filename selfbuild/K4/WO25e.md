# WO25e — Memory for the drag estimate
Only edit src/aeroforge/core/fc/memory.py. Add one typed instance field to Memory.__init__ after leg_end:
- drag: list[float], initially [0.0, 0.0]. It is the estimated horizontal acceleration caused by air drag in m/s², north then east.
Add one line for this field to the class docstring. Keep every other line of the file exactly as it is.
## Acceptance
- tests/selfbuild/test_wo25e.py and lint pass.
