"""Body-frame shortest rotation from sensor estimate to command."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_attitude_error() -> None:
    from aeroforge.core.fc.attitude import attitude_error

    identity = (1.0, 0.0, 0.0, 0.0)
    roll = (0.8, 0.6, 0.0, 0.0)
    pitch = (0.8, 0.0, 0.6, 0.0)
    cases = [
        (roll, roll, (0, 0, 0)),
        (roll, identity, (-1.2, 0, 0)),
        (identity, (0.8, 0, 0, 0.6), (0, 0, 1.2)),
        (roll, pitch, (-0.96, 0.96, -0.72)),
        (pitch, roll, (0.96, -0.96, 0.72)),
        (identity, (1, 0, 1e-13, 0), (0, 2e-13, 0)),
    ]
    for current, target, expected in cases:
        for a in (-1, 1):
            for b in (-1, 1):
                got = attitude_error(tuple(a * x for x in current), tuple(b * x for x in target))
                assert isinstance(got, tuple)
                for value, want in zip(got, expected, strict=True):
                    assert math.isclose(value, want, rel_tol=1e-10, abs_tol=1e-16), (got, expected)
    assert attitude_error(identity, (0, -1, 0, 0)) == (-2, 0, 0)


if __name__ == "__main__":
    test_attitude_error()
    print("WO3 acceptance: PASS")
