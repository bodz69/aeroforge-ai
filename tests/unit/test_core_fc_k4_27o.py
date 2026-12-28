import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_way_home_length():
    import math
    from itertools import pairwise
    from random import Random

    from aeroforge.core.fc.way_home import way_home

    # One corner behind, one ahead: on is 72 m, back is 189 m.
    assert way_home((20., 40.), [(100., 0.), (0., 50.)], 1, [(12., 22., 5.)]) == [(0., 50.)]
    assert way_home((80., 10.), [(100., 0.), (0., 50.)], 1, [(40., 8., 5.)]) == [(100., 0.)]
    assert way_home((80., 10.), [(100., 0.), (0., 50.)], 1, []) == []

    def gap(a, b, z):
        n = 400
        return min(math.dist((a[0] + k / n * (b[0] - a[0]), a[1] + k / n * (b[1] - a[1])), z[:2]) for k in range(n + 1)) - z[2]

    rng = Random(27)
    seen = {"none": 0, "straight": 0, "corners": 0}
    for _ in range(250):
        corners = [(rng.uniform(-90, 90), rng.uniform(-90, 90)) for _ in range(rng.randint(1, 4))]
        index = rng.randint(0, len(corners))
        here = (rng.uniform(-90, 90), rng.uniform(-90, 90))
        zones = [(rng.uniform(-70, 70), rng.uniform(-70, 70), rng.uniform(4, 14)) for _ in range(rng.randint(1, 3))]
        ways = [[], corners[:index][::-1], corners[index:]]
        paths = [[here, *w, (0., 0.)] for w in ways]
        gaps = [min(gap(a, b, z) for a, b in pairwise(p) for z in zones) for p in paths]
        if any(abs(g - 1) < 0.2 for g in gaps):
            continue  # too close to the limit for the sampled distance of this exam
        free = [(sum(math.dist(a, b) for a, b in pairwise(p)), i) for i, (p, g) in enumerate(zip(paths, gaps)) if g > 1]
        got = way_home(here, corners, index, zones)
        want = ways[min(free)[1]] if free else None
        assert got == want, (here, corners, index, zones, got, want)
        seen["none" if got is None else "corners" if got else "straight"] += 1
    assert min(seen.values()) > 10, seen


if __name__ == "__main__":
    test_way_home_length()
