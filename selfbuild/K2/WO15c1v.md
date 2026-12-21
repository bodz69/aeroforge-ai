# WO15c1v — Always regulate velocity, including before barometer initialization

Create only `src/aeroforge/core/fc/demand.py`. Python 3.12, strict types. No comments, demos or docstrings.
Sensor estimates only, never truth. One function demand(s: Memory, i: int, target: float, accel: float, dt: float) -> float.
Import these existing symbols:
- aeroforge.core.fc.memory.Memory
- aeroforge.core.fc.position.position_p (five scalar arguments, returns float)
- aeroforge.core.fc.velocity.velocity_pid (nine scalar arguments, returns a pair of floats)
Step 1. Desired speed defaults to 0.0. Only if s.initialized, replace desired speed with
position_p using target, s.p[i], 0.55 and two limits (1.5 and 1.0 for i == 2, otherwise 3.0 and 3.0).
Step 2. ALWAYS call velocity_pid once with desired speed, s.v[i], accel, s.vi[i], dt, 1.3, 0.25, 0.03, 1.2.
Store second result into s.vi[i] and return first result. No early return.
Example before initialization, speed measurement 0.4, accel 2, initial integral 0, dt 0.1 gives -0.59 and stores -0.01.

## Acceptance
- tests/selfbuild/test_wo15c1.py, Ruff and strict mypy pass.
