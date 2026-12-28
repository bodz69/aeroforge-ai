# WO27k — Read new waypoints
Only create src/aeroforge/core/fc/link_route.py. No examples or I/O. Import math and: from typing import Any
Define read_route(value: Any) -> list[tuple[float, float]] | None. It returns None for every wrong input and never raises.
1. value must be a list with 1 to 5 entries.
2. Every entry w must be a dict with exactly the keys "north_m", "east_m".
3. Take x = w["north_m"], y = w["east_m"]. The type of each must be exactly int or float (so bool is wrong), math.isfinite must be True and abs of it at most 200.
4. Append (float(x), float(y)) and return the list at the end.
## Acceptance
- tests/selfbuild/test_wo27k.py and lint pass.
