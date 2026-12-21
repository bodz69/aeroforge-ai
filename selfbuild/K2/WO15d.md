# WO15d — Attitude and rate cascade

Create only `src/aeroforge/core/fc/inner.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Implement inner(s: Memory, desired: Quat, gyro: Vec, moments: Vec, dt: float) -> Vec.
Import Memory from memory. Use these existing functions, no reimplementation:
1. Compute attitude_error from attitude with s.q and desired, in that order.
2. Pass this error and gains (4,4,2) to attitude_p from attitude_p to get the desired rates.
3. For each axis i with moment m=moments[i], call rate_pid from rate with desired rate component,
gyro[i], s.previous[i], s.ri[i], dt, 12*m, m, 0.0, 0.1. Collect first results as torques,
save second results into s.ri[i]. After all three axes set s.previous to gyro.
4. Return the three torques in a fixed length tuple. Example zero attitude error and gyro with
nonzero initial integrals within bounds returns these integrals as torques.

Keep the module short. No demo, comments, docstrings or explanations in the file.
Existing fully qualified symbols (import each directly from its module):
- aeroforge.core.fc.memory.Memory
- aeroforge.core.fc.attitude.attitude_error
- aeroforge.core.fc.attitude_p.attitude_p
- aeroforge.core.fc.rate.rate_pid

Use positional arguments only. Existing API types in argument order:
attitude_error(Quat, Quat) -> Vec
attitude_p(Vec, Vec) -> Vec
rate_pid(float, float, float, float, float, float, float, float, float) -> tuple[float,float]
Use explicit element indices for a fixed length return triple.

Vec and Quat are shorthand in this specification only. Spell out tuple types in annotations or define local aliases. Never import Vec or Quat.

## Acceptance
- tests/selfbuild/test_wo15d.py, Ruff and strict mypy pass.
