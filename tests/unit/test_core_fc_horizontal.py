"""North or east position and velocity estimation."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_horizontal() -> None:
    from aeroforge.core.fc.horizontal import horizontal

    cases = [
        ((10, 1, 2, 0.5, (11.75, 1), 0.2, 0.4), (10.95, 1.6)),
        ((10, 1, 2, 0.5, None, 0.2, 0.4), (10.75, 2)),
        ((2, -1, 0, 0.5, (0, 0), 0.5, 0.2), (0.75, -0.8)),
        ((-1, 2, -1, 1, (3, -2), 1, 0), (3, 1)),
        ((-1, 2, -1, 1, (3, -2), 0, 1), (0.5, -2)),
    ]
    for args, expected in cases:
        got = horizontal(*args)
        assert isinstance(got, tuple) and math.dist(got, expected) < 1e-12
    x, v = 0.0, 0.0
    for i in range(400):
        fix = ((i + 1) / 400, 1) if i % 40 == 39 else None
        x, v = horizontal(x, v, 0, 0.0025, fix, 0.5, 1)
    assert math.dist((x, v), (1, 1)) < 0.0001


if __name__ == "__main__":
    test_horizontal()
    print("WO10 acceptance: PASS")
