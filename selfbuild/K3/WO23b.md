# WO23b — Wrap monitor and guidance
Create only src/aeroforge/core/fc/pilot.py. Strict typing. No comments, docstrings, tests, helpers or demos.
Import Gate from aeroforge.core.fc.gate, monitor from aeroforge.core.fc.monitor and guidance from aeroforge.core.fc.guidance.
Only define class Pilot inheriting Gate. Inherit constructor and arm unchanged.
Only define method step(self, now: float, position: tuple[float,float,float], velocity: tuple[float,float,float],
dt: float, link: bool, pct: float, fix: bool, gps: tuple[float,float]) -> tuple[tuple[float,float,float],list[str]].
Follow these steps exactly, no other logic. Only sensor feedback, never truth.
1. Save self.flight.mode (a string) as old.
2. If old equals "DISARMED" return (0.,0.,0.) paired with empty list immediately.
3. Obtain messages by calling monitor(self, now, position, link, pct, fix, gps).
4. Obtain target by calling guidance(self, now, position, velocity, dt). Result is a single triple. Do not unpack.
5. If self.flight.mode differs from old, append the string "MODE_" plus self.flight.mode to messages.
6. Return the pair of target and messages.
Example old ARMED changing to TAKEOFF produces ["MODE_TAKEOFF"].
## Acceptance
- tests/selfbuild/test_wo23b.py, Ruff and strict mypy pass.
