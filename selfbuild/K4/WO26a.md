# WO26a — Operator permission
Only edit src/aeroforge/core/fc/link_permit.py. Rewrite the body of permit(g: Gate, command: str) -> str. Keep the signature. No writes, no other functions, no examples.
1. If g.action is one of "HOLD", "RTL", "LAND" (a protective action is running) and command is not "LAND", return "LINK_PROTECTED". Do not look at g.active.
2. Otherwise return "accepted" if g.flight.mode is in the list of modes that allow the command: "HOLD" from TAKEOFF, MISSION, NAV. "RTL" from TAKEOFF, MISSION, NAV, HOLD. "LAND" from TAKEOFF, MISSION, NAV, HOLD, RTL.
3. In every other case, including unsupported commands, return "LINK_MODE".
A module-level dict from command to a tuple of modes is enough. can_transition is no longer needed, remove its import.
## Acceptance
- tests/selfbuild/test_wo26a.py and lint pass.
