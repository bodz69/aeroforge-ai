# WO9 — Barometric altitude and vertical speed

Create only `src/aeroforge/core/fc/vertical.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

`vertical(height: float, speed: float, accel: float, dt: float, baro: float | None, alpha: float, beta: float) -> tuple[float,float]`

Positive up. Accel is gravity-compensated upward acceleration from rotated IMU. dt > 0 is IMU seconds.
1. Predict height by adding speed times dt and half accel times dt squared. Predict speed by adding accel times dt.
2. Without a new barometer reading return those predictions.
3. Otherwise residual is baro minus predicted height. Add alpha times residual to predicted height
   and beta times residual to predicted speed (beta in inverse seconds). Return corrected height and speed.
Example (10,1,2,0.5,11.75,0.2,0.4) predicts (10.75,2) and returns (10.95,2.4).

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo9_vertical.py` exits 0.
