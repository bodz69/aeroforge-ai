"""Exam WO1a (rotor geometry). Plain python or pytest."""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_positions_and_signs() -> None:
    from aeroforge.core.fc.geometry import rotor_positions, spin_signs

    r = math.sqrt(0.5)
    expected = [(r, r), (-r, r), (-r, -r), (r, -r)]
    got = rotor_positions(4, 1.0)
    assert len(got) == 4
    for (ex, ey), (gx, gy) in zip(expected, got, strict=True):
        assert math.isclose(ex, gx, abs_tol=1e-9) and math.isclose(ey, gy, abs_tol=1e-9), got
    for n in (6, 8):
        pts = rotor_positions(n, 0.3)
        assert len(pts) == n
        for j in range(n // 2):
            a = (j + 0.5) * 2 * math.pi / n
            assert math.isclose(pts[j][0], 0.3 * math.cos(a), abs_tol=1e-9)
            assert math.isclose(pts[j][1], 0.3 * math.sin(a), abs_tol=1e-9)
            assert math.isclose(pts[j + n // 2][0], -pts[j][0], abs_tol=1e-12)
            assert math.isclose(pts[j + n // 2][1], -pts[j][1], abs_tol=1e-12)
    assert spin_signs(4) == [1, -1, 1, -1]
    assert spin_signs(6) == [1, -1, 1, -1, 1, -1]


if __name__ == "__main__":
    test_positions_and_signs()
    print("WO1a acceptance: PASS")
