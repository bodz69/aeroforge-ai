import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_phase() -> None:
    from aeroforge.core.fc.phase import phase

    h = (0, 0, -6)
    points = [(20, 1, -6), (20, 22, -6)]
    for mode, index, target, label in (
        ("ARMED", 0, (0, 0, 0), None),
        ("TAKEOFF", 0, h, "takeoff"),
        ("MISSION", 0, points[0], "waypoint_1"),
        ("MISSION", 1, points[1], "waypoint_2"),
        ("HOLD", 2, points[1], None),
        ("RTL", 2, h, "return_to_launch"),
        ("LAND", 2, (0, 0, 1), "return_to_launch"),
        ("DISARMED", 2, (0, 0, 0), None),
    ):
        assert phase(mode, index, points, h) == (target, label)


if __name__ == "__main__":
    test_phase()
