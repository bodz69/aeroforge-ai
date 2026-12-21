"""Single-axis rate control using gyro samples."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_rate_pid() -> None:
    from aeroforge.core.fc.rate import rate_pid

    cases = [
        ((2, 1, 0.5, 0.09, 0.1, 0.4, 0.2, 0.01, 0.1), (0.45, 0.1)),
        ((-2, -1, -0.5, -0.09, 0.1, 0.4, 0.2, 0.01, 0.1), (-0.45, -0.1)),
        ((0, 1, 1, 0.1, 0.1, 0.4, 0.2, 0.01, 0.1), (-0.32, 0.08)),
        ((4, 0, 0, 0, 0.0025, 0, 0.2, 2, 0.1), (0.002, 0.002)),
        ((0, 0, 0.01, 0, 0.0025, 1, 1, 0.003, 0), (0.012, 0)),
        ((1e-6, 0, 0, 0, 0.0025, 0, 0.00004, 0, 1), (1e-13, 1e-13)),
    ]
    for args, expected in cases:
        got = rate_pid(*args)
        assert isinstance(got, tuple)
        for value, want in zip(got, expected, strict=True):
            assert math.isclose(value, want, rel_tol=1e-10, abs_tol=1e-16), (args, got)


if __name__ == "__main__":
    test_rate_pid()
    print("WO2 acceptance: PASS")
