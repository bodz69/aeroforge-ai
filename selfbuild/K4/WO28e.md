# WO28e — Gains of the horizontal control
Only edit src/aeroforge/core/fc/steer.py. s.params is a dict with the parameters by name. Replace the fixed numbers, everything else stays:
1. After the assert: p = s.params
2. Give track one more argument at the end: (p["POS_ALONG_P"], p["POS_SIDE_P"])
3. In the filter of s.drag the number 0.2 becomes p["NAV_DRAG_FILTER_S"].
4. In the last line both numbers 2.0 become p["VEL_H_P"] and the limit 8.0 becomes p["NAV_ACCEL_MPS2"].
## Acceptance
- tests/selfbuild/test_wo28e.py and lint pass.
