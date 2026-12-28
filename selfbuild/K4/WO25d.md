# WO25d — Wire straight legs into outer
Only change src/aeroforge/core/fc/outer.py. Import steer from aeroforge.core.fc.steer.
In outer, if s.cruise_mps is not None, take both horizontal accelerations from one call: north, east = steer(s, (target[0], target[1]), acceleration, dt).
Otherwise keep the two existing demand calls for north and east. In both cases keep the existing down demand, hover_force and thrust_setpoint. Do not change the signature.
No examples, tests or I/O. Keep all other lines.
## Acceptance
- tests/selfbuild/test_wo25d.py and lint pass.
