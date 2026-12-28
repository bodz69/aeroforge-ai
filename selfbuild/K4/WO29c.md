# WO29c — GPS speed corrects the attitude
Only edit src/aeroforge/core/fc/estimate.py. A wrong attitude makes the speed drift away from the speed of the GPS. Use that error to correct the attitude. Add two imports:
from aeroforge.core.fc.level import level
from aeroforge.core.fc.shorten import shorten
Right after the line a = inertial(s, gyro, accel, dt) and before the loop add:
1. if gps is not None and s.initialized:
2. Inside: residual = shorten((gps[3] - s.v[0] - a[0] * dt, gps[4] - s.v[1] - a[1] * dt), 0.2)
3. Inside: s.q = level(s.q, residual, s.params["EST_GPS_TILT_WEIGHT"])
Everything else stays. The function still returns a.
## Acceptance
- tests/selfbuild/test_wo29c.py and lint pass.
