"""Velocity feedback with measured inertial acceleration."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_velocity_pid() -> None:
    from aeroforge.core.fc.velocity import velocity_pid

    cases = [
        ((3, 1, 0.5, 0.09, 0.1, 2, 0.2, 0.3, 0.1), (3.95, 0.1)),
        ((-3, -1, -0.5, -0.09, 0.1, 2, 0.2, 0.3, 0.1), (-3.95, -0.1)),
        ((0, 1, 0, 0.1, 0.05, 1, 0.4, 0.2, 0.1), (-0.92, 0.08)),
        ((1, 1, 2, 0, 0.01, 1, 1, 0.5, 0), (-1, 0)),
        ((1e-11, 0, 0, 0, 0.01, 0, 1, 0, 1), (1e-13, 1e-13)),
    ]
    for args, expected in cases:
        got = velocity_pid(*args)
        assert isinstance(got, tuple)
        for value, want in zip(got, expected, strict=True):
            assert math.isclose(value, want, rel_tol=1e-10), (got, expected)


if __name__ == "__main__":
    test_velocity_pid()
    print("WO6 acceptance: PASS")
