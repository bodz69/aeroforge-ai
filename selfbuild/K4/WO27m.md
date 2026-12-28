# WO27m — Names of the new commands
Only edit src/aeroforge/core/fc/link_name.py. Before the final return "" of name add: if command is "SET_ZONES" and set(body) is exactly {"command", "zones"}, return command. If command is "REROUTE" and set(body) is exactly {"command", "waypoints"}, return command. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo27m.py and lint pass.
