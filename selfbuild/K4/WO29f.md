# WO29f — Protective actions use the stop
Only edit src/aeroforge/core/fc/escalate.py. Add one more parameter at the end of escalate: stop: tuple[float, float, float] | None = None. It is the place where a fast vehicle can stop.
1. go_home gets stop as a third argument: go_home(g, position, stop)
2. g.anchor = position becomes g.anchor = position if stop is None else stop
Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29f.py and lint pass.
