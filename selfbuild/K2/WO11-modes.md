# WO11 — Declarative mode transitions

Create only `src/aeroforge/core/fc/modes.py`. Python 3.12, stdlib only, full type hints, no demo.
Use only sensor readings or sensor-derived estimates for feedback, never simulator truth.

Expose TRANSITIONS as a dict[str, tuple[str, ...]] of allowed destinations for each source.
Implement `can_transition(source: str, destination: str) -> bool` using this table.

1. Use the nominal sequence DISARMED → ARMED → TAKEOFF → MISSION → HOLD → RTL → LAND → DISARMED.
2. NAV is an alternative to MISSION, with the same predecessor and successor.
3. Also allow ARMED → DISARMED for cancellation, TAKEOFF → HOLD, HOLD → MISSION or NAV,
   and direct LAND from TAKEOFF, MISSION, NAV and HOLD.
4. Only the listed edges are allowed. Unknown states and self transitions return False.
Example DISARMED → ARMED is True, DISARMED → TAKEOFF is False. This table expresses mode adjacency only.

## Acceptance
- Implement the stated signature and behavior.
- `python tests/selfbuild/test_wo11_modes.py` exits 0.
