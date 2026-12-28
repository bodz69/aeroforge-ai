import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_stop_point():
    import math

    from aeroforge.core.fc.stop_point import stop_point

    here = (10., -20., -7.)
    assert stop_point(here, (0., 0., 0.), 6.) is None and stop_point(here, (2.1, -2.8, 3.), 6.) is None, "3.5 m/s is slow"
    for speed, brake in [(3.6, 6.), (6., 6.), (10., 6.), (10., 4.)]:
        got = stop_point(here, (0.6 * speed, -0.8 * speed, 1.5), brake)
        far = speed * speed / (2 * brake)
        assert got is not None and math.dist(got, (10 + 0.6 * far, -20 - 0.8 * far, -7.)) < 1e-9, (speed, brake)


if __name__ == "__main__":
    test_stop_point()
