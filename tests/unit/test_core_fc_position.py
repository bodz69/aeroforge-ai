"""Position P controller."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_position() -> None:
    from aeroforge.core.fc.position import position_p

    for goal, expected in [(-10, -5), (10, 3), (1, 0), (0, -0.5), (2, 0.5)]:
        assert position_p(goal, 1, 0.5, 5, 3) == expected
    assert math.isclose(position_p(1e-12, 0, 0.1, 1, 1), 1e-13, rel_tol=1e-10)
    assert position_p(-1, 0, 1, 0, 1) == 0


if __name__ == "__main__":
    test_position()
    print("WO7 acceptance: PASS")
