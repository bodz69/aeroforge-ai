# WO11a — Allowed destination data

Create only `src/aeroforge/core/fc/mode_table.py`. Python 3.12. Define only the constant
TRANSITIONS of type dict[str, tuple[str, ...]]. No functions or imports.
Use only sensor-derived feedback, never simulator truth. This table requires no feedback.

1. Each of the eight uppercase mode names below is a source. Store its allowed destinations as a tuple.
2. Encode exactly the following policy without inferring any extra edges.
   DISARMED can only arm (ARMED). ARMED can cancel (DISARMED) or enter TAKEOFF.
   TAKEOFF permits MISSION, NAV, HOLD and LAND. Both MISSION and NAV permit only HOLD and LAND.
   HOLD permits MISSION, NAV, RTL and LAND. RTL permits only LAND. LAND permits only DISARMED.
3. Example RTL has 1 destination, LAND. It cannot disarm directly. There are 17 edges total.

## Acceptance
- `python tests/selfbuild/test_wo11a_mode_table.py` exits 0.
