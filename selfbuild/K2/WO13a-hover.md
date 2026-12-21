# WO13a — Hover force and closed-loop integration exam

Create only `src/aeroforge/core/fc/hover.py`. Python 3.12, full type hints, no imports or demo.
Feedback must use sensor readings only, never simulator truth. The integration exam connects the existing
estimators, controllers and mixer. Implement only the conversion between velocity PID and thrust setpoint.

`hover_force(accel: tuple[float,float,float], mass: float, gravity: float) -> tuple[float,float,float]`

1. Input is commanded inertial acceleration in NED, m/s². Subtract positive gravity from its down component.
2. Multiply all three resulting components by vehicle mass in kg. Return NED thrust force in newtons.
Example (1,−2,3), mass 2, gravity 10 gives specific force (1,−2,−7), then (2,−4,−14).

Preserve full float precision throughout. No rounding. A north acceleration of 1e-6 at mass 2 gives 2e-6 N.

## Acceptance
- `python tests/selfbuild/test_wo13_hover.py` exits 0.
- Both vehicles recover from (1,−1,−8) to hold (0,0,−10) with noisy sensor feedback. Over the last 3 of
  12 seconds, position error stays below 1 m and speed below 0.55 m/s. Truth is reserved for scoring.
