# WO28c — Gains of the altitude loop
Only edit src/aeroforge/core/fc/demand.py. s.params is a dict with the parameters by name. Axis 2 (down) gets its gains from it, axes 0 and 1 keep the fixed numbers they have now.
The new body of demand:
1. p = s.params
2. If i == 2: limits = (p["NAV_CLIMB_MPS"], p["NAV_DESCENT_MPS"]) and gains = (p["POS_D_P"], p["VEL_D_P"], p["VEL_D_I"], p["VEL_D_D"])
   Otherwise: limits = (3.0, 3.0) and gains = (0.55, 1.3, 0.25, 0.03)
3. desired_speed = 0.0. If s.initialized: desired_speed = position_p(target, s.p[i], gains[0], *limits)
4. result = velocity_pid(desired_speed, s.v[i], accel, s.vi[i], dt, gains[1], gains[2], gains[3], 1.2)
5. s.vi[i] = result[1] and return result[0], as now.
## Acceptance
- tests/selfbuild/test_wo28c.py and lint pass.
