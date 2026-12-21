# WO15c — Position and velocity cascade

Create only `src/aeroforge/core/fc/outer.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Implement outer(s: Memory, target: Vec, acceleration: Vec, mass: float, dt: float) -> tuple[Quat, float].
Import Memory from memory. Use the existing functions below, without reimplementing them.
1. For each NED axis i, if s.initialized call position_p from position with target[i], s.p[i],
gain 0.55 and nonnegative speed limits. Use (3,3) on north and east and (1.5,1) on down.
If uninitialized, requested speed is zero on every axis.
2. Call velocity_pid from velocity with requested speed, s.v[i], acceleration[i], s.vi[i], dt,
kp 1.3, ki 0.25, kd 0.03, limit 1.2. Save second output back in s.vi[i]. Collect first outputs in NED order.
3. Call hover_force from hover with a fixed-length triple of these three demands, mass,
and GRAVITY from aeroforge.core.vehicle. Return thrust_setpoint from thrust applied to this force.
Example initialized at rest, target 20 m north gives speed 3, integral 0.075 at dt=0.1 and demand 3.975 north.

Keep the module short. No demo, comments, docstrings or explanations in the file.
Existing fully qualified symbols (import each directly from its module):
- aeroforge.core.fc.memory.Memory
- aeroforge.core.fc.position.position_p
- aeroforge.core.fc.velocity.velocity_pid
- aeroforge.core.fc.hover.hover_force
- aeroforge.core.fc.thrust.thrust_setpoint

## Acceptance
- tests/selfbuild/test_wo15c.py, Ruff and strict mypy pass.
