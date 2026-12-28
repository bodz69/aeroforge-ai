# WO29l — The link receives the speed
Only edit src/aeroforge/core/fc/link.py. Add one more parameter at the end of Link.receive: velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)
Give it to self.commands.apply as the last argument, after position. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29l.py and lint pass.
