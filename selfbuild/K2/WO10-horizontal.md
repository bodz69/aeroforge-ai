# WO10 — North or east position and velocity estimation

Create only `src/aeroforge/core/fc/horizontal.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

`horizontal(position: float, speed: float, accel: float, dt: float, gps: tuple[float,float] | None, alpha: float, beta: float) -> tuple[float,float]`

One horizontal axis at a time. Acceleration is rotated IMU acceleration in NED. dt is seconds.
1. Predict position by adding speed times dt and half accel times dt squared. Predict speed by adding accel times dt.
2. For missing or invalid GPS the caller passes None. Return predicted position and speed in that case.
3. A valid fix supplies (position, speed) in metres and m/s. Move predicted position a fraction alpha toward GPS
   position and predicted speed a fraction beta toward GPS speed. Return both corrected values in that order.
Example (10,1,2,0.5,(11.75,1),0.2,0.4) predicts (10.75,2) and returns (10.95,1.6).

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo10_horizontal.py` exits 0.
