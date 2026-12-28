# WO29e — Stop before turning home
Only edit src/aeroforge/core/fc/go_home.py. Add one more parameter at the end of go_home: stop: tuple[float, float, float] | None = None. It is the place where a fast vehicle can stop.
1. First line of the function: start = position if stop is None else stop
2. way_home gets (start[0], start[1]) instead of (position[0], position[1]).
3. After the line that sets g.flight.way add: if stop is not None: g.flight.way.insert(0, (stop[0], stop[1], g.flight.home[2]))
Everything else stays. Without a stop nothing changes.
## Acceptance
- tests/selfbuild/test_wo29e.py and lint pass.
