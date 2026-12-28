# WO27o — Compare whole ways home
Only edit src/aeroforge/core/fc/way_home.py. There is one mistake: the lengths are compared without the first and the last leg. path_length(points) leaves out the leg from here to the first point and the leg from the last point to home (0.0, 0.0), and gives 0 for a way with a single corner.
Compare path_length([here] + points + [(0.0, 0.0)]) instead. The function still returns points only. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo27o.py and lint pass.
