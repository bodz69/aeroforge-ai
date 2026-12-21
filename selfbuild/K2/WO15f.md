# WO15f — Stateful sensor to motor step

Create only `src/aeroforge/core/fc/controller.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Import Any from typing. Use dict[str, Any] for the vehicle with nested dictionaries. Do not import List or Tuple.
Reading.values is tuple[float, ...] and Reading.fix is bool | None. Memory() takes no arguments.
Implement class Controller. Constructor takes vehicle: dict[str, Any], stores it, creates self.state
as a new Memory from memory and extracts moments triple xx, yy, zz from vehicle["inertia_kgm2"].
Method step(self, sensors: list[Reading], setpoint: Vec, dt: float) -> list[float].
Reading is from aeroforge.core.sim6.sensors. Only use kind, values and fix. No Sim or Truth.
1. Map kind to values for readings whose fix is not False. Always have gyro and accel.
Form fixed-length gyro and accel triples by indexing 0,1,2 of each values tuple.
GPS is the optional "gps" values tuple. Baro is first element of "baro" values if present else None.
2. Use the four existing functions below from their namesake modules within aeroforge.core.fc.
Call estimate with self.state, gyro, accel, GPS, baro, dt to obtain NED acceleration.
3. Call outer with self.state, setpoint, acceleration, vehicle["mass_kg"], dt to obtain desired quaternion and thrust.
4. Call inner with self.state, desired quaternion, gyro, moments, dt for torques.
5. Return motors with vehicle, thrust and torques. Keep the same state across calls.
Example level at rest before first baro gives equal hover commands, even for a nonzero target.

Keep the module short. No demo, comments, docstrings or explanations in the file.
Existing fully qualified symbols (import each directly from its module):
- Memory from aeroforge.core.fc.memory
- estimate from aeroforge.core.fc.estimate
- outer from aeroforge.core.fc.outer
- inner from aeroforge.core.fc.inner
- motors from aeroforge.core.fc.motors

Use positional arguments only. Existing API types in argument order:
estimate(Memory, Vec, Vec, tuple[float, ...] | None, float | None, float) -> Vec
outer(Memory, Vec, Vec, float, float) -> tuple[Quat, float]
inner(Memory, Quat, Vec, Vec, float) -> Vec
motors(dict[str, Any], float, Vec) -> list[float]

Vec and Quat are shorthand in this specification only. Spell out tuple types in annotations or define local aliases. Never import Vec or Quat.

Never create packages or edit dependencies. Review current checks separately from historical feedback.

## Acceptance
- tests/selfbuild/test_wo15f.py, Ruff and strict mypy pass.
