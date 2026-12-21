# WO15e — Normalize allocated rotor speeds

Create only `src/aeroforge/core/fc/motors.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Implement motors(vehicle: dict[str, Any], thrust: float, torques: Vec) -> list[float].
1. Call allocate from aeroforge.core.fc.mixer with vehicle, thrust and the three separate torque values.
It returns clipped squared rotor speeds in (rad/s)², in rotor order.
2. Convert vehicle["motor"]["max_rpm"] to rad/s using 2π/60.
3. Return every square root divided by this cap, in order, with full precision.
Example 2500 squared speed and cap 100 rad/s gives 0.5.

Keep the module short. No demo, comments, docstrings or explanations in the file.
Existing fully qualified symbols (import each directly from its module):
- aeroforge.core.fc.mixer.allocate

Use positional arguments only. Existing API types in argument order:
allocate(dict[str, Any], float, float, float, float) -> list[float]

Vec and Quat are shorthand in this specification only. Spell out tuple types in annotations or define local aliases. Never import Vec or Quat.

## Acceptance
- tests/selfbuild/test_wo15e.py, Ruff and strict mypy pass.
