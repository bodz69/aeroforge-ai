# WO29h — Find the stop when something fails
Only edit src/aeroforge/core/fc/monitor.py. Add one more parameter at the end of monitor: velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)
Import the ready function: from aeroforge.core.fc.stop_point import stop_point
Before the last line add: stop = stop_point(position, velocity, g.params.get("NAV_BRAKE_MPS2", 6.0))
Give it to respond as the last argument: respond(g, now, position, bad_flags, stop). Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29h.py and lint pass.
