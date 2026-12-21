# WO15b1r — Update quaternion and return NED acceleration

Create only `src/aeroforge/core/fc/inertial.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
One function inertial(s: Memory, gyro: Vec, accel: Vec, dt: float) -> Vec.
No comments, docstrings, additional functions or math imports. Use these exact existing symbols:
- aeroforge.core.fc.memory.Memory (s.q is the attitude quaternion)
- aeroforge.core.fc.complementary.complementary (call once with s.q, gyro, accel, dt, 0.04 in order)
- aeroforge.core.sim6.model.rotate (pure quaternion vector rotation)
- aeroforge.core.vehicle.GRAVITY (positive scalar)
Save the complementary result into s.q. Call rotate with this new s.q and accel.
Return the three rotated components with GRAVITY added to the third only.
Example zero gyro, level rest accel (0,0,-9.80665) returns zero and leaves identity attitude unchanged.

Vec and Quat are shorthand in this specification only. Spell out tuple types in annotations or define local aliases. Never import Vec or Quat.

Round 3 after interruption. Previous patch removed unused math successfully. Judge current checks independently.

## Acceptance
- tests/selfbuild/test_wo15b1.py, Ruff and strict mypy pass.
