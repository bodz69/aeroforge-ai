# WO8 — Gyro and accelerometer complementary attitude filter

Create only `src/aeroforge/core/fc/complementary.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

`complementary(q: tuple[float,float,float,float], gyro: tuple[float,float,float], accel: tuple[float,float,float], dt: float, gain: float) -> tuple[float,float,float,float]`

1. q=(w,x,y,z) is a unit FRD-to-NED quaternion. Predicted body down d is
   (2(xz−wy), 2(yz+wx), 1−2(x²+y²)).
2. For nonzero specific force, measured down m is negative accel divided by its length.
   Add gain times cross(m,d) to the gyro in rad/s. For zero accel just use gyro.
3. With corrected rate (a,b,c), form quaternion derivative as half of
   (−xa−yb−zc, wa+yc−zb, wb+za−xc, wc+xb−ya).
4. Return q plus dt times derivative, normalized to unit length.

Example level q, gyro (0,0,2), accel (0,0,−9.81), dt 0.1, gain 1 gives (1,0,0,0.1) divided by sqrt(1.01).

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo8_complementary.py` exits 0.
