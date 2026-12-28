# WO27b — Is a path clear of the zones
Only create src/aeroforge/core/fc/path_clear.py. No examples or I/O. Import the ready function: from aeroforge.core.fc.leg_distance import leg_distance
A zone is a tuple (north, east, radius). leg_distance(a, b, c) gives the distance from point c to the segment from a to b.
Define path_clear(path: list[tuple[float, float]], zones: list[tuple[float, float, float]]) -> bool:
Go over all pairs of neighbours a = path[i], b = path[i + 1] and over all zones z. If leg_distance(a, b, (z[0], z[1])) is less than z[2] + 1.0, return False. After all of them return True.
## Acceptance
- tests/selfbuild/test_wo27b.py and lint pass.
