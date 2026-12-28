import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_shorten():
    import math

    from aeroforge.core.fc.shorten import shorten

    for v in ((3., 4.), (-3., 4.), (0., -5.), (5., 0.), (-4., -3.)):
        for limit in (0.5, 1., 4.999):
            got = shorten(v, limit)
            want = (v[0] * limit / 5, v[1] * limit / 5)
            assert isinstance(got, tuple) and math.dist(got, want) < 1e-12
        for limit in (5., 5.001, 100.):
            assert shorten(v, limit) == v
    assert shorten((0., 0.), 1.) == (0., 0.)


if __name__ == "__main__":
    test_shorten()
