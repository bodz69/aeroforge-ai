# WO28g — Weights of the barometer
Only edit src/aeroforge/core/fc/baro_update.py. s.params is a dict with the parameters by name. In the call of vertical the last two arguments, 0.08 and 0.08, become s.params["EST_BARO_POS_WEIGHT"] and s.params["EST_BARO_VEL_WEIGHT"], in this order. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28g.py and lint pass.
