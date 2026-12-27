# WO25c — Horizontal controller for admitted missions
Only create src/aeroforge/core/fc/steer.py. Import Memory, track, velocity_pid from their respective aeroforge.core.fc modules memory, track, velocity.
Define steer(s: Memory, end: tuple[float,float], accel: tuple[float,float], dt: float) -> tuple[float,float]. Only estimated state. Require s.cruise_mps is not None. If end differs from s.leg_end, shift the old leg_end into leg_start and store end in leg_end. Keep endpoints unchanged otherwise.
When s.initialized use track(s.leg_start, end, (s.p[0],s.p[1]), s.cruise_mps) as desired horizontal velocity. Otherwise desired velocity is (0.0,0.0). For each i=0,1 use velocity_pid(desired component, s.v[i], accel[i], s.vi[i], dt, 1.3, 0.25, 0.03, 1.2) returning acceleration and new integral. Update s.vi[i]. Return the two accelerations as a pair. No vertical changes.
Keep the implementation concise. No main block, examples, tests, print or other I/O. Preserve all unrelated code. Use annotated signatures and no unused imports.
## Acceptance
- tests/selfbuild/test_wo25c.py, Ruff and strict mypy pass.
