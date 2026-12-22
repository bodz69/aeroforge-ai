# WO23a — Translate sensor status into fault edges
Create only src/aeroforge/core/fc/monitor.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
Only import Gate from aeroforge.core.fc.gate, hazards from aeroforge.core.fc.hazards and
respond from aeroforge.core.fc.respond. No comments or docstrings.
Define monitor(g: Gate, now: float, position: tuple[float,float,float], link: bool,
pct: float, fix: bool, gps: tuple[float,float]) -> list[str].
If g.flight.mode is ARMED or DISARMED return empty list immediately.
Get bad flags by calling hazards with link, pct, fix, gps, position, g.params["BAT_LOW_PCT"] in order.
Return respond(g, now, position, bad flags). No other logic.
Example in MISSION if GPS differs by 30m then NAV triggers immediately.

## Acceptance
- tests/selfbuild/test_wo23a.py, Ruff and strict mypy pass.
