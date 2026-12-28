import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_level():
    import math

    from aeroforge.core.fc.level import level
    from aeroforge.core.fc.rotation import rotate

    half = math.sqrt(0.5)
    for q in ((1., 0., 0., 0.), (half, 0., 0., half), (0.8, 0.1, -0.2, math.sqrt(0.31))):
        assert math.dist(level(q, (0., 0.), 0.1), q) < 1e-12 and math.dist(level(q, (0.5, -0.3), 0.), q) < 1e-12
        for north, east, gain in [(0.2, 0., 0.1), (0., 0.2, 0.1), (-0.3, 0.4, 0.2)]:
            new = level(q, (north, east), gain)
            assert math.isclose(math.hypot(*new), 1., abs_tol=1e-12)
            up, before = rotate(new, (0., 0., -10.)), rotate(q, (0., 0., -10.))
            # Too slow to the north: the thrust has to lean more to the north.
            assert (up[0] - before[0]) * north >= -1e-12 and (up[1] - before[1]) * east >= -1e-12
            if q == (1., 0., 0., 0.):
                turn = gain * math.hypot(north, east)
                assert math.dist(up[:2], (gain * north * 10, gain * east * 10)) < 0.01, (up, turn)
    a, b = 0.5 * 0.2 * 0.4, 0.5 * 0.2 * 0.3
    w, x, y, z = 0.5, 0.5, -0.5, 0.5
    n = (w - a * x - b * y, x + a * w + b * z, y + b * w - a * z, z + a * y - b * x)
    assert math.dist(level((w, x, y, z), (-0.3, 0.4), 0.2), [v / math.hypot(*n) for v in n]) < 1e-12


if __name__ == "__main__":
    test_level()
