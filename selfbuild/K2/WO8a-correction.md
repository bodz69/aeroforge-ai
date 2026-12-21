# WO8a — Accelerometer tilt correction

Create only `src/aeroforge/core/fc/correction.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

`corrected_rate(q: tuple[float,float,float,float], gyro: tuple[float,float,float], accel: tuple[float,float,float], gain: float) -> tuple[float,float,float]`

1. For zero specific force return gyro unchanged. Otherwise measured down m is negative accel divided by its length.
2. For unit FRD-to-NED q=(w,x,y,z), predicted down in body d is (2(xz−wy), 2(yz+wx), 1−2(x²+y²)).
3. Correction e is (my dz−mz dy, mz dx−mx dz, mx dy−my dx). Never normalize e.
4. Return gyro plus gain times e, component by component.
Example identity, gyro (0,1,2), accel (0,−3,−4), gain 2 gives m=(0,0.6,0.8), e=(0.6,0,0), result (1.2,1,2).

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo8a_correction.py` exits 0.
