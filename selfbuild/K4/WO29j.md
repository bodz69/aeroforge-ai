# WO29j — Operator commands use the stop
Only edit src/aeroforge/core/fc/link_action.py. Add one more parameter at the end of action: velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)
Import the ready function: from aeroforge.core.fc.stop_point import stop_point
1. After the line if result == "accepted": add as first line inside: stop = stop_point(position, velocity, g.params.get("NAV_BRAKE_MPS2", 6.0))
2. g.anchor = position becomes g.anchor = position if stop is None else stop
3. go_home gets stop as a third argument: go_home(g, position, stop)
Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29j.py and lint pass.
