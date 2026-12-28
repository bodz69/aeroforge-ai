# WO28f — Weights of the GPS
Only edit src/aeroforge/core/fc/gps_axis.py. s.params is a dict with the parameters by name. In the call of horizontal the last two arguments 0.02 and 0.8 become s.params["EST_GPS_POS_WEIGHT"] and s.params["EST_GPS_VEL_WEIGHT"]. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28f.py and lint pass.
