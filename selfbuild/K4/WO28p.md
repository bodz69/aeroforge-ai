# WO28p — Take the margin from the parameters
Only edit src/aeroforge/core/fc/go_home.py. In the call of way_home give one more argument at the end: g.params.get("NAV_ZONE_MARGIN_M", 1.0)
Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28p.py and lint pass.
