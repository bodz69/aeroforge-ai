# WO29k — Commands carry the speed
Only edit src/aeroforge/core/fc/link_gate.py. Add one more parameter at the end of Commands.apply: velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)
Give it to action as the last argument: action(self.gate, cmd_name, now, position, velocity). Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29k.py and lint pass.
