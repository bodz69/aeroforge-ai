import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_leg_distance():
    import math

    from aeroforge.core.fc.leg_distance import leg_distance

    cases = [((0., 0.), (10., 0.), (5., 3.), 3.), ((0., 0.), (10., 0.), (-3., 4.), 5.), ((0., 0.), (10., 0.), (13., -4.), 5.),
             ((2., 1.), (2., 1.), (5., 5.), 5.), ((0., 0.), (0., -8.), (6., -2.), 6.), ((-3., -3.), (3., 3.), (2., -2.), math.sqrt(8))]
    for a, b, c, want in cases:
        assert math.isclose(leg_distance(a, b, c), want, abs_tol=1e-9), (a, b, c)
        assert math.isclose(leg_distance(b, a, c), want, abs_tol=1e-9), (b, a, c)
    # Compare with a fine sampling of the segment.
    a, b, c = (-40., 12.), (75., 61.), (20., 30.)
    near = min(math.dist((a[0] + k / 20000 * (b[0] - a[0]), a[1] + k / 20000 * (b[1] - a[1])), c) for k in range(20001))
    assert math.isclose(leg_distance(a, b, c), near, abs_tol=1e-4)


if __name__ == "__main__":
    test_leg_distance()
