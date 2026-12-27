# WO25a — Leg memory
Only edit src/aeroforge/core/fc/memory.py. Add three typed instance fields to Memory.__init__. cruise_mps is float or None, initially None (historical K2/K3 caller). leg_start and leg_end are each tuple[float,float] initially (0.0,0.0), horizontal planned endpoints. Preserve everything else.
Keep the implementation concise. No main block, examples, tests, print or other I/O. Preserve all unrelated code. Use annotated signatures and no unused imports.
## Acceptance
- tests/selfbuild/test_wo25a.py, Ruff and strict mypy pass.
