# WO15c2t — Build a fixed triple for hover_force

Create only `src/aeroforge/core/fc/outer.py`. Strict Python 3.12. Sensor estimates only, never truth.
Define local aliases Vec for tuple[float,float,float] and Quat for tuple[float,float,float,float].
Import Memory from aeroforge.core.fc.memory, demand from aeroforge.core.fc.demand,
hover_force from aeroforge.core.fc.hover, GRAVITY from aeroforge.core.vehicle,
thrust_setpoint from aeroforge.core.fc.thrust. No other imports. No comments or docstrings.
One function outer(s: Memory, target: Vec, acceleration: Vec, mass: float, dt: float) -> tuple[Quat,float].
Obtain three named scalar variables north, east, down by calling demand three times.
Each call takes s, axis index, target component, acceleration component, dt (positional).
Use index 0 for north, 1 for east, 2 for down. No loops, comprehensions, tuple() calls or lists.
Call hover_force with exactly three arguments: the literal triple (north, east, down), mass, GRAVITY.
Pass the resulting force to thrust_setpoint and return its result directly.
Example zero demands at mass 2 produce identity attitude and collective 19.6133.

## Acceptance
- tests/selfbuild/test_wo15c.py, Ruff and strict mypy pass. Evaluate only the current candidate.
