# WO25g — Smaller GPS position gain
Only edit src/aeroforge/core/fc/gps_axis.py. In the call of horizontal change the position gain from 0.05 to 0.02. The velocity gain stays 0.8. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo25g.py and lint pass.
