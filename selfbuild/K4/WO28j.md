# WO28j — Radius of a waypoint
Only edit src/aeroforge/core/fc/progress.py. Add one more parameter at the end of progress: radius: float = 0.9
In the call of advance_waypoint the fixed number 0.9 becomes radius. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28j.py and lint pass.
