import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_track_gains():
    import math

    from aeroforge.core.fc.track import track

    a, b = (12., -6.), (72., 74.)
    u, v = 0.6, 0.8
    for gains in (None, (0.55, 0.95), (0.4, 1.5), (1.2, 0.3)):
        ka, ks = gains or (0.55, 0.95)
        more = () if gains is None else (gains,)
        for speed in (1., 7.25):
            for along, cross in ((100, 0), (60, 1.2), (15, -4), (0.4, 0), (-20, 0.5), (0, 0)):
                p = (b[0]-along*u+cross*v, b[1]-along*v-cross*u)
                f, g = min(speed, max(-speed, ka*along)), ks*cross
                scale = speed / max(speed, math.hypot(f, g))
                assert math.dist(track(a, b, p, speed, *more), (scale*(f*u-g*v), scale*(f*v+g*u))) < 1e-10
            want = min(speed, 5*ka)
            assert math.dist(track(a, a, (9., -10.), speed, *more), (0.6*want, 0.8*want)) < 1e-10


if __name__ == "__main__":
    test_track_gains()
