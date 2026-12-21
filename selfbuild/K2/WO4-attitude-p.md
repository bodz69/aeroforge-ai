# WO4 — Attitude proportional control

Create only `src/aeroforge/core/fc/attitude_p.py`. Python 3.12, stdlib, full type hints.
Use only sensor-derived feedback, never simulator truth. The input error is the body-frame
output of attitude_error from the estimated and requested attitudes.

`attitude_p(error: tuple[float, float, float], gains: tuple[float, float, float]) -> tuple[float, float, float]`

Multiply each error by that axis's proportional gain in inverse seconds.
Return the three desired body rates in rad/s in roll, pitch, yaw order. No additional factor of two.
For error (0.1, −0.2, 0.3) and gains (4, 5, 2) the result is (0.4, −1, 0.6).

## Acceptance
- No coupling between axes. Preserve signs and small signals.
- `python tests/selfbuild/test_wo4_attitude_p.py` exits 0.
