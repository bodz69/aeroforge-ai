# WO28q — Limit for the position check
Only edit src/aeroforge/core/fc/hazards.py. Add one more parameter at the end of hazards: far: float = 10.0
In the line of nav_fault the fixed number 10.0 becomes far. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28q.py and lint pass.
