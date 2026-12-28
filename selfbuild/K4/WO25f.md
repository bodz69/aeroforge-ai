# WO25f — Measure air drag with the accelerometer
Only create src/aeroforge/core/fc/drag.py. Import rotate from aeroforge.core.fc.rotation and GRAVITY from aeroforge.core.vehicle. No examples or I/O.
Rotor thrust always acts along the vertical axis of the body. The part of the measured force that is perpendicular to this axis is therefore air drag.
Define one pure function measured_drag(q: tuple[float, float, float, float], accel: tuple[float, float, float]) -> tuple[float, float].
q is the attitude from body to NED. accel is the measured acceleration in NED, m/s².
1. force = (accel[0], accel[1], accel[2] - GRAVITY).
2. axis = rotate(q, (0.0, 0.0, 1.0)).
3. along = force[0] * axis[0] + force[1] * axis[1] + force[2] * axis[2].
4. Return (force[0] - along * axis[0], force[1] - along * axis[1]).
## Acceptance
- tests/selfbuild/test_wo25f.py and lint pass.
