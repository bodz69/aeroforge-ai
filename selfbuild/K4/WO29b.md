# WO29b — Turn the attitude by a speed error
Only create src/aeroforge/core/fc/level.py. No examples or I/O. Import math. Define Quat = tuple[float, float, float, float]
Define level(q: Quat, residual: tuple[float, float], gain: float) -> Quat. residual is the speed error north and east.
1. a = 0.5 * gain * residual[1]
2. b = -0.5 * gain * residual[0]
3. w, x, y, z = q
4. n = (w - a * x - b * y, x + a * w + b * z, y + b * w - a * z, z + a * y - b * x)
5. size = math.hypot(n[0], n[1], n[2], n[3]). Return the tuple of the four numbers of n, each divided by size.
## Acceptance
- tests/selfbuild/test_wo29b.py and lint pass.
