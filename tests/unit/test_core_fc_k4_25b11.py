import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_unit():
    import math

    from aeroforge.core.fc.leg_unit import unit

    for start in ((0., 0.), (12., -6.), (-150.5, 80.25)):
        for degrees in range(0, 360, 15):
            for length in (0.01, 1., 5., 250.):
                want = (math.cos(math.radians(degrees)), math.sin(math.radians(degrees)))
                end = (start[0] + length * want[0], start[1] + length * want[1])
                got = unit(start, end)
                assert isinstance(got, tuple) and math.dist(got, want) < 1e-9
        assert unit(start, start) == (0., 0.)


if __name__ == "__main__":
    test_unit()
