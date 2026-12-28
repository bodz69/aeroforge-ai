# WO27p — Zones with absurd numbers
Only edit src/aeroforge/core/fc/link_zones.py. math.isfinite raises OverflowError for a very large int such as 10 ** 400, and that would stop the flight software. The function must return None instead.
Replace the check for finite values by: if any(abs(v) > 10000 or not math.isfinite(v) for v in (north_m, east_m, radius_m)): return None. In this order abs comes first, so math.isfinite never sees such an int. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo27p.py and lint pass.
