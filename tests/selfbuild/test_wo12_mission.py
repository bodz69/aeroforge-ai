"""Waypoint sequencer."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_mission() -> None:
    from aeroforge.core.fc.mission import advance_waypoint

    origin = (0.0, 0.0, 0.0)
    points = [(3.0, 4.0, 0.0), origin, origin, (0.0, 0.0, -5.0)]
    original = points.copy()
    assert advance_waypoint([], 0, origin, 1) == 0
    for i, radius, expected in [(0, 4.99, 0), (0, 5, 1), (1, 0, 2), (2, 0, 3), (3, 4, 3), (3, 5, 4), (4, 9, 4)]:
        got = advance_waypoint(points, i, origin, radius)
        assert type(got) is int and got == expected, (i, got)
        assert points == original
    assert advance_waypoint(points, 0, (3, 4, 1e-13), 1e-14) == 0


if __name__ == "__main__":
    test_mission()
    print("WO12 acceptance: PASS")
