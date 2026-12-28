# WO28h — Weight of the accelerometer
Only edit src/aeroforge/core/fc/inertial.py. s.params is a dict with the parameters by name. In the call of complementary the last argument 0.04 becomes s.params["EST_ACCEL_WEIGHT"]. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28h.py and lint pass.
