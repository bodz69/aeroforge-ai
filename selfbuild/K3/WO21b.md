# WO21b — Declare emergency mode authority
Create only src/aeroforge/core/fc/override.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
No imports. Define a module constant EMERGENCY of type dict[str,tuple[str,...]].
For each airborne source TAKEOFF MISSION NAV HOLD RTL LAND allow exactly the same emergency
destinations HOLD RTL LAND. No other sources. This table supplements normal mission transitions.
Define override(mode: str, action: str) -> str. Return action if it is an allowed emergency destination for mode.
Otherwise keep mode. Examples MISSION with RTL gives RTL, DISARMED with LAND stays DISARMED.

## Acceptance
- tests/selfbuild/test_wo21b.py, Ruff and strict mypy pass.
