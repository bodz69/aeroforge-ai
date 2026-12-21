# WO8b — Gyro and accelerometer complementary attitude filter

Create only `src/aeroforge/core/fc/complementary.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

`complementary(q: tuple[float,float,float,float], gyro: tuple[float,float,float], accel: tuple[float,float,float], dt: float, gain: float) -> tuple[float,float,float,float]`

1. Import corrected_rate from aeroforge.core.fc.correction. Obtain (a,b,c) by calling corrected_rate(q, gyro, accel, gain).
2. For q=(w,x,y,z) and h=0.5 times dt, compute four components:
   w + h times (−xa−yb−zc), x + h times (wa+yc−zb),
   y + h times (wb+za−xc), z + h times (wc+xb−ya).
3. Divide each component by the length of this new four-vector and return the tuple.
Use half the time step in all four components. No other correction.

Example level q, gyro (0,0,2), accel (0,0,−9.81), dt 0.1, gain 1 gives (1,0,0,0.1) divided by sqrt(1.01).

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo8_complementary.py` exits 0.
