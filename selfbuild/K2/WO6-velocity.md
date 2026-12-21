# WO6 — Single-axis NED velocity PID

Create only `src/aeroforge/core/fc/velocity.py`, Python 3.12, no imports or demo.
Use only sensor estimates for feedback, never simulator truth. One call per NED axis.

`velocity_pid(target: float, measured: float, accel: float, integral: float, dt: float, kp: float, ki: float, kd: float, limit: float) -> tuple[float, float]`

1. Error is target velocity minus estimated velocity (m/s).
2. Add ki times error times positive dt to the previous integral acceleration and clamp to ±limit (limit ≥ 0).
3. Accel is measured inertial acceleration in m/s², already gravity compensated. Derivative term is −kd times accel.
4. Return (kp times error plus new integral plus derivative term, new integral) in m/s². No gravity offset here.

Example (3,1,0.5,0.09,0.1,2,0.2,0.3,0.1) gives error 2, integral 0.13 clipped to 0.1, output (3.95,0.1).

## Acceptance
- Signed derivative, clamping and release pass.
- `python tests/selfbuild/test_wo6_velocity.py` exits 0.
