# WO27l — Take over new waypoints
Only create src/aeroforge/core/fc/reroute.py. No examples or I/O. Import: from aeroforge.core.fc.gate import Gate
Define reroute(g: Gate, route: list[tuple[float, float]]) -> str. It replaces the waypoints that are left, during a hold of the operator.
1. If g.action is one of "HOLD", "RTL", "LAND" return "LINK_PROTECTED" and change nothing.
2. If g.hold is not True or g.flight.mode is not "HOLD" return "LINK_MODE" and change nothing.
3. Set g.flight.points to the list of (n, e, g.flight.home[2]) for every (n, e) in route, g.flight.index = 0, g.flight.way = [], g.flight.mode = "MISSION" and g.hold = False. Return "accepted".
## Acceptance
- tests/selfbuild/test_wo27l.py and lint pass.
