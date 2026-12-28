# WO27c — Choose the way home
Only create src/aeroforge/core/fc/way_home.py. No examples or I/O. Import the ready function: from aeroforge.core.fc.path_clear import path_clear
path_clear(path, zones) tells if all legs of a path are clear. All points are tuples (north, east). Home is (0.0, 0.0).
Define way_home(here: tuple[float, float], corners: list[tuple[float, float]], index: int, zones: list[tuple[float, float, float]]) -> list[tuple[float, float]] | None
corners are the corners of the mission in flight order. corners[:index] were already flown, corners[index:] not yet.
1. Three possible lists of points on the way home, in this order: nothing in between: []. Back over the flown corners, last one first: corners[:index] reversed. On over the remaining corners: corners[index:].
2. For each of them build the full path [here] + points + [(0.0, 0.0)]. Skip it if path_clear(path, zones) is False.
3. Among those that are left, return the points (not the full path) of the one whose full path is shortest. The length is the sum of math.dist over neighbours. On a tie the earlier one wins.
4. If none is left return None.
## Acceptance
- tests/selfbuild/test_wo27c.py and lint pass.
