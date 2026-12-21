# WO16a — One mission transition

Create only `src/aeroforge/core/fc/progress.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Implement progress(mode: str, index: int, points: list[Vec], position: Vec, home: Vec, landed: bool) -> tuple[str, int].
Inputs include estimated NED position, a nonempty route at cruise altitude and home at that altitude.
Return next mode and next zero-based waypoint index, after at most ONE transition per call.
Index stays unchanged except in MISSION. Stay in current mode unless the following rule applies.
- DISARMED stays DISARMED. ARMED goes to TAKEOFF.
- TAKEOFF goes to MISSION when absolute down error from home[2] is at most 0.4 m.
- MISSION: obtain new index using advance_waypoint from mission with points, index, position and radius 0.9.
Enter HOLD only when the NEW index equals len(points).
- HOLD goes to RTL. RTL goes to LAND when Euclidean 3D distance to home is at most 0.75 m.
- LAND goes to DISARMED only when landed is True.
If mode changes, enforce can_transition from modes on old and new modes, raising ValueError on denial.
Example last waypoint reached at index 2 of 3 returns ("HOLD",3), then ("RTL",3) next call.

## Acceptance
- tests/selfbuild/test_wo16a.py, Ruff and strict mypy pass.
