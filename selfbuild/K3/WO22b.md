# WO22b — Hold, land locally or follow normal guidance
Create only src/aeroforge/core/fc/guidance.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
Import Gate from aeroforge.core.fc.gate. Define guidance(g: Gate, now: float, position: tuple[float,float,float],
velocity: tuple[float,float,float], dt: float) -> tuple[float,float,float].
If g.action is HOLD and g.flight.mode is HOLD: before six seconds since g.started return g.anchor immediately.
At six seconds or later change g.flight.mode to LAND.
Otherwise leave mode unchanged. From here always call g.flight.step(position, velocity, dt) exactly once.
This existing method updates mode and checks touchdown, returning a pair (target, edges).
If AFTER the call g.flight.mode is LAND and g.action is HOLD or LAND, return local landing target
using g.anchor north, g.anchor east, and 1.0 down. In every other case return the method's target unchanged.
Example landing at anchor (12,5,-8) returns (12,5,1) until disarmed. No GPS dependency.

## Acceptance
- tests/selfbuild/test_wo22b.py, Ruff and strict mypy pass.
