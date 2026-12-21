# WO15b — Update the navigation estimate

Create only `src/aeroforge/core/fc/estimate.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Implement estimate(s: Memory, gyro: Vec, accel: Vec, gps: tuple[float, ...] | None, baro: float | None, dt: float) -> Vec.
Memory comes from memory.py. Each function below comes from its namesake module, except the two named imports.
1. Update s.q with complementary(s.q, gyro, accel, dt, 0.04).
2. Rotate accel by this NEW quaternion using only the pure function rotate from aeroforge.core.sim6.model.
Add GRAVITY from aeroforge.core.vehicle to the rotated down component. This gives NED acceleration.
3. On first non-None baro only, initialize s.p[2] to minus baro and set s.initialized True.
4. For i=0 and 1, update s.p[i], s.v[i] from horizontal with current position, velocity, NED acceleration
component, dt, fix, alpha 0.05 and beta 0.8. Fix is None for absent GPS else pair (gps[i],gps[i+3]).
5. Update down using vertical with negated down position, velocity and acceleration, dt, baro, 0.08, 0.08.
Negate both returned values to store down position and velocity. Return NED acceleration as a triple.
Example level stationary, first baro 8, no GPS gives down -8 and zero acceleration.

## Acceptance
- tests/selfbuild/test_wo15b.py, Ruff and strict mypy pass.
