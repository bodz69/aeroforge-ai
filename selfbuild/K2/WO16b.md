# WO16b — Mission targets and event labels

Create only `src/aeroforge/core/fc/phase.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Implement phase(mode: str, index: int, points: list[Vec], home: Vec) -> tuple[Vec, str | None].
Return a pair of NED target and active verifier step name. home is (0,0,-altitude) at cruise height.
- TAKEOFF targets home with label takeoff.
- MISSION targets points[index] with label waypoint_N where N is index plus one (decimal).
- HOLD targets the last waypoint with no label (None). Here index equals len(points).
- RTL targets home with label return_to_launch.
- LAND targets (0,0,1) for continued downward demand until touchdown. Keep label return_to_launch.
- Otherwise target (0,0,0) with no label.
Example MISSION at index 1 uses the second waypoint and label waypoint_2. Do not mutate inputs.

Keep the module short. No demo, comments, docstrings or explanations in the file.

## Acceptance
- tests/selfbuild/test_wo16b.py, Ruff and strict mypy pass.
