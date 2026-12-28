# WO28b — Gains of the attitude loops
Only edit src/aeroforge/core/fc/inner.py. s.params is a dict with the parameters by name. Replace the fixed gains, everything else stays:
1. First line of the function: p = s.params
2. The gains (4.0, 4.0, 2.0) become (p["ATT_ROLL_P"], p["ATT_PITCH_P"], p["ATT_YAW_P"]).
3. The three gains given to rate_pid for axis 0 become p["RATE_ROLL_P"] * moments[0], p["RATE_ROLL_I"] * moments[0], p["RATE_ROLL_D"] * moments[0]. The last argument 0.1 stays.
4. Axis 1 the same way with RATE_PITCH_P, RATE_PITCH_I, RATE_PITCH_D and moments[1]. Axis 2 with RATE_YAW_P, RATE_YAW_I, RATE_YAW_D and moments[2].
## Acceptance
- tests/selfbuild/test_wo28b.py and lint pass.
