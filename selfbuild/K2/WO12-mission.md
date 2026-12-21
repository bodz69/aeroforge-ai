# WO12 — Waypoint sequencer

Create only `src/aeroforge/core/fc/mission.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

`advance_waypoint(waypoints: list[tuple[float,float,float]], index: int, position: tuple[float,float,float], radius: float) -> int`

Waypoints and estimated position are NED metres. Radius is nonnegative. Do not mutate the list.
1. Index ranges from zero to the list length inclusive. Length means finished, including an empty mission.
2. If finished, keep that index. Otherwise measure 3D Euclidean distance to only the current waypoint.
3. Advance by exactly one if distance ≤ radius. Otherwise keep index.
Example [(3,4,0),(5,5,0)], index 0, position (0,0,0), radius 5 gives 1 because distance is 5.

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo12_mission.py` exits 0.
