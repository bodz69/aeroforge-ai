# WO27j — Read a list of zones
Only create src/aeroforge/core/fc/link_zones.py. No examples or I/O. Import math and: from typing import Any
Define read_zones(value: Any) -> list[tuple[float, float, float]] | None. It returns None for every wrong input and never raises.
1. value must be a list with at most 8 entries. An empty list is fine and gives [].
2. Every entry z must be a dict with exactly the keys "north_m", "east_m", "radius_m".
3. Take x = z["north_m"], y = z["east_m"], r = z["radius_m"]. The type of each must be exactly int or float (so bool is wrong) and math.isfinite must be True.
4. r must be greater than 0.
5. Append (float(x), float(y), float(r)) and return the list at the end.
## Acceptance
- tests/selfbuild/test_wo27j.py and lint pass.
