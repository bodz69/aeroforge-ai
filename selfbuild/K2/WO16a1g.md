# WO16a1g — Check a single mode decision

Create only `src/aeroforge/core/fc/transition.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use only the specified mode permission function.
One function transition(mode: str, at_height: bool, finished: bool, at_home: bool, landed: bool) -> str.
No comments or docstrings. Import can_transition from aeroforge.core.fc.modes.
Choose a destination using only the CURRENT mode and the specified flag. At most one edge.
ARMED always selects TAKEOFF. TAKEOFF selects MISSION if at_height. MISSION selects HOLD if finished.
HOLD always selects RTL. RTL selects LAND if at_home. LAND selects DISARMED if landed.
In all other cases return the input mode unchanged, including DISARMED.
When a destination differs, ask can_transition(mode, destination). Raise ValueError on False.
Return the destination otherwise. Example HOLD with all flags True returns RTL, never LAND.

Regression: previous candidate bypassed the permission check on five edges.
Separate selecting the destination from checking permission. No early return of a different mode.
There must be one common permission check for ALL six transitions including ARMED and LAND.
The exam disables each source in turn to test this.

## Acceptance
- tests/selfbuild/test_wo16a1.py, Ruff and strict mypy pass.
