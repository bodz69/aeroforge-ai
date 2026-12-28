# WO27a — Distance from a point to a leg
Only create src/aeroforge/core/fc/leg_distance.py. No examples or I/O.
Define leg_distance(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float: the shortest distance from point c to the straight segment from a to b.
1. dn = b[0] - a[0], de = b[1] - a[1], square = dn * dn + de * de.
2. If square is 0 return math.dist(a, c).
3. f = ((c[0] - a[0]) * dn + (c[1] - a[1]) * de) / square, then limit f to the range 0.0 to 1.0.
4. Return math.dist((a[0] + f * dn, a[1] + f * de), c).
## Acceptance
- tests/selfbuild/test_wo27a.py and lint pass.
