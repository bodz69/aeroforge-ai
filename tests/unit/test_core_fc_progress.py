import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_progress() -> None:
    from unittest.mock import patch

    from aeroforge.core.fc.progress import progress

    h = (0, 0, -8)
    points = [(20, 0, -8), (0, 20, -8)]
    assert progress("MISSION", 0, points, points[0], h, True) == ("MISSION", 1)
    assert progress("MISSION", 1, points, points[1], h, True) == ("HOLD", 2)
    m, i = "ARMED", 0
    for pos, expected, index in (
        ((0, 0, 0), "TAKEOFF", 0),
        ((0, 0, -7.5), "TAKEOFF", 0),
        ((2, 0, -7.7), "MISSION", 0),
        (points[1], "MISSION", 0),
        ((19, 0, -8), "MISSION", 0),
        ((19.2, 0, -8), "MISSION", 1),
        (points[1], "HOLD", 2),
        (h, "RTL", 2),
        ((0, 0.8, -8), "RTL", 2),
        ((0, 0.7, -8), "LAND", 2),
        ((0, 0, 0), "LAND", 2),
    ):
        m, i = progress(m, i, points, pos, h, False)
        assert (m, i) == (expected, index), (m, i)
    assert progress(m, i, points, h, h, True) == ("DISARMED", 2)
    assert progress("DISARMED", i, points, h, h, False) == ("DISARMED", 2)
    with patch.dict("aeroforge.core.fc.mode_table.TRANSITIONS", {"HOLD": ()}):
        try:
            progress("HOLD", i, points, h, h, False)
        except ValueError:
            return
        raise AssertionError("transition denial ignored")


if __name__ == "__main__":
    test_progress()
