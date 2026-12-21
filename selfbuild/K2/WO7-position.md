# WO7 — Position P controller

Create only `src/aeroforge/core/fc/position.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

`position_p(target: float, measured: float, kp: float, negative_limit: float, positive_limit: float) -> float`

One NED axis. Both speed limits are nonnegative magnitudes in m/s.
1. Subtract estimated position in metres from target.
2. Multiply by kp (inverse seconds).
3. Return velocity limited below by minus negative_limit and above by positive_limit.
Example target −10, measured 1, kp 0.5 gives −5.5, clipped to −5 for climb limit 5 and descent limit 3.

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo7_position.py` exits 0.
