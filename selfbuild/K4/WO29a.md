# WO29a — Trust the accelerometer only when it shows gravity
Only edit src/aeroforge/core/fc/inertial.py. While the vehicle speeds up or brakes, the accelerometer does not show where down is. Then it must not correct the attitude.
1. Add at the top: import math
2. At the start of inertial: weight = s.params["EST_ACCEL_WEIGHT"]
3. If abs(math.hypot(accel[0], accel[1], accel[2]) - GRAVITY) > s.params["EST_ACCEL_GATE_MPS2"]: weight = 0.0
4. Give weight to complementary as its last argument instead of s.params["EST_ACCEL_WEIGHT"]. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29a.py and lint pass.
