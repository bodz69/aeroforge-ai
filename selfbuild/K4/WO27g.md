# WO27g — Prepare a return
Only create src/aeroforge/core/fc/go_home.py. No examples or I/O. Import these ready names:
- from aeroforge.core.fc.gate import Gate
- from aeroforge.core.fc.way_home import way_home
Define go_home(g: Gate, position: tuple[float, float, float]) -> str:
1. corners is the list of (p[0], p[1]) for every p in g.flight.points.
2. way = way_home((position[0], position[1]), corners, g.flight.index, g.zones)
3. If way is None return "LAND" and change nothing.
4. Otherwise set g.flight.way to the list of (n, e, g.flight.home[2]) for every (n, e) in way, and return "RTL".
## Acceptance
- tests/selfbuild/test_wo27g.py and lint pass.
