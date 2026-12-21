"""Barometric altitude and vertical speed."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_vertical() -> None:
    from aeroforge.core.fc.vertical import vertical
    from aeroforge.core.vehicle import GRAVITY

    cases = [
        ((10, 1, 2, 0.5, 11.75, 0.2, 0.4), (10.95, 2.4)),
        ((10, 1, 2, 0.5, None, 0.2, 0.4), (10.75, 2)),
        ((2, -1, 0, 0.5, 0, 0.5, 0.2), (0.75, -1.3)),
        ((0, 0, -GRAVITY, 0.1, None, 1, 1), (-0.005 * GRAVITY, -0.1 * GRAVITY)),
    ]
    for args, expected in cases:
        got = vertical(*args)
        assert isinstance(got, tuple) and math.dist(got, expected) < 1e-12
    h, v = 0.0, 0.0
    for i in range(4000):
        h, v = vertical(h, v, 0, 0.0025, 10 if i % 8 == 7 else None, 0.1, 0.12)
    assert math.dist((h, v), (10, 0)) < 0.001


if __name__ == "__main__":
    test_vertical()
    print("WO9 acceptance: PASS")
