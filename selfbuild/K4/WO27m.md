# WO27m — Names of the new commands
Only edit src/aeroforge/core/fc/link_name.py. Before the final return "" of name add: two checks. First: if command == "SET_ZONES" and set(body) == {"command", "zones"}: return command. Second: if command == "REROUTE" and set(body) == {"command", "waypoints"}: return command. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo27m.py and lint pass.
