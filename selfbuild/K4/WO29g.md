# WO29g — Hand the stop on
Only edit src/aeroforge/core/fc/respond.py. Add one more parameter at the end of respond: stop: tuple[float, float, float] | None = None
Give it to escalate as the last argument: escalate(g, now, position, stop). Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29g.py and lint pass.
