import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_leg_vector():
    import math

    from aeroforge.core.fc.track import track

    for speed in (1., 3., 7.25, 10.):
        for x, y in ((3, 4), (4, 3), (0, 5), (5, 0)):
            for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
                u, v = sx*x/5, sy*y/5
                a = (12., -6.)
                b = (a[0]+100*u, a[1]+100*v)
                for along, cross in ((100, 0), (60, 1.2), (15, -4), (0.4, 0), (-20, 0.5), (0, 0)):
                    p = (b[0]-along*u+cross*v, b[1]-along*v-cross*u)
                    f, g = min(speed, max(-speed, 0.55*along)), 0.95*cross
                    scale = speed / max(speed, math.hypot(f, g))
                    want = (scale*(f*u-g*v), scale*(f*v+g*u))
                    got = track(a, b, p, speed)
                    assert math.dist(got, want) < 1e-10 and math.hypot(*got) <= speed + 1e-12
        assert track(a, a, a, speed) == (0., 0.)
        assert math.dist(track(a, a, (9., -10.), speed), (0.6*min(speed, 2.75), 0.8*min(speed, 2.75))) < 1e-10


if __name__ == "__main__":
    test_leg_vector()
