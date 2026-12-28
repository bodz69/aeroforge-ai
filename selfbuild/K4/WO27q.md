# WO27q — Waypoints with absurd numbers
Only edit src/aeroforge/core/fc/link_route.py. math.isfinite raises OverflowError for a very large int such as 10 ** 400, and that would stop the flight software. The function must return None instead.
In the two checks with math.isfinite swap the two conditions, so that abs(...) > 200 comes first: if abs(x) > 200 or not math.isfinite(x): return None. The same for y. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo27q.py and lint pass.
