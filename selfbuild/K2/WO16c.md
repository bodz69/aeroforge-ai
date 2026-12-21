# WO16c — Sensor-driven flight executive

Create only `src/aeroforge/core/fc/flight.py`. Python 3.12, strict type hints, no demo, no suppressions.
Feedback must come only from sensors or sensor-derived estimates. Never access simulator truth.
Use existing aeroforge.core.fc modules. Vec means tuple[float, float, float], Quat means tuple[float, float, float, float].
Implement class Flight. Constructor takes points: list[Vec] (nonempty NED route), altitude: float (positive).
Store route and home (0,0,-altitude). Start self.mode DISARMED, self.index 0 and a zero touchdown timer.
arm(self) -> None checks can_transition from modes to ARMED, raising ValueError if denied, then sets mode ARMED.
Method step(self, position: Vec, velocity: Vec, dt: float) -> tuple[Vec, list[tuple[str, str]]].
Use these existing functions from their namesake modules in aeroforge.core.fc:
1. Get old label via phase(self.mode, self.index, points, home), which returns target and label.
2. Accumulate dt only while LAND and estimated down position >= -0.20 and absolute down speed <= 0.18.
Reset timer to zero otherwise. Landed means timer >= 0.5 seconds.
3. Update self.mode and self.index using progress with current mode, index, points, position, home and landed.
4. Get new target and new label from phase with updated mode and index.
5. Return new target and event list. Only when label changes, append (old label, "end") if old label
was not None, then (new label, "start") if new label is not None. No repeats.
Example entering MISSION from TAKEOFF emits [("takeoff","end"),("waypoint_1","start")].

Keep the module short. No demo, comments, docstrings or explanations in the file.
Existing fully qualified symbols (import each directly from its module):
- can_transition from aeroforge.core.fc.modes
- phase from aeroforge.core.fc.phase
- progress from aeroforge.core.fc.progress

Use positional arguments only. Existing API types in argument order:
phase(str, int, list[Vec], Vec) -> tuple[Vec, str | None]
progress(str, int, list[Vec], Vec, Vec, bool) -> tuple[str, int]
can_transition(str, str) -> bool

Vec and Quat are shorthand in this specification only. Spell out tuple types in annotations or define local aliases. Never import Vec or Quat.

Never create packages or edit dependencies. Review current checks separately from historical feedback.

## Acceptance
- tests/selfbuild/test_wo16c.py, Ruff and strict mypy pass.
