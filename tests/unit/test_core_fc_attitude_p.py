"""Desired body rates from sensor-derived attitude errors."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_attitude_p() -> None:
    from aeroforge.core.fc.attitude_p import attitude_p

    cases = [
        ((0.1, -0.2, 0.3), (4, 5, 2), (0.4, -1, 0.6)),
        ((-1, 0, 1), (0, 4, 0), (0, 0, 0)),
        ((-1e-13, 0, -0.9), (3, 2, 0.5), (-3e-13, 0, -0.45)),
        ((0, 1.5, 0), (1, 3, 5), (0, 4.5, 0)),
    ]
    for error, gains, expected in cases:
        got = attitude_p(error, gains)
        assert isinstance(got, tuple)
        for value, want in zip(got, expected, strict=True):
            assert math.isclose(value, want, rel_tol=1e-10), (got, expected)


if __name__ == "__main__":
    test_attitude_p()
    print("WO4 acceptance: PASS")
