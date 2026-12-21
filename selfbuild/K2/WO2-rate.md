# WO2 — Single-axis body rate PID

Create only `src/aeroforge/core/fc/rate.py`. Python 3.12, stdlib only, full type hints.
Use only sensor readings for feedback, never simulator truth. No hidden state.

`rate_pid(target: float, measured: float, previous: float, integral: float, dt: float, kp: float, ki: float, kd: float, limit: float) -> tuple[float, float]`

1. Error is target body rate minus current gyro rate, in rad/s.
2. Add ki times error times dt to the previous integral torque. Clamp the result to ±limit.
3. Derivative torque is minus kd times the change in gyro rate (measured minus previous) divided by dt.
4. Return (kp times error plus clamped integral torque plus derivative torque, clamped integral torque).
Assume dt > 0 seconds and limit ≥ 0. Torques are in N m.

Example (2, 1, 0.5, 0.09, 0.1, 0.4, 0.2, 0.01, 0.1) gives error 1, integral 0.11 clipped to 0.1,
derivative −0.05 and result (0.45, 0.1).

## Acceptance
- Correct signs, saturation and recovery, derivative on measurement without setpoint kick.
- `python tests/selfbuild/test_wo2_rate.py` exits 0.
