import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_progress_radius():
    from aeroforge.core.fc.progress import progress

    home, points = (0., 0., -8.), [(20., 0., -8.), (0., 20., -8.)]
    near, far = (19.2, 0., -8.), (17.5, 0., -8.)
    assert progress("MISSION", 0, points, near, home, False) == ("MISSION", 1)
    assert progress("MISSION", 0, points, far, home, False) == ("MISSION", 0)
    assert progress("MISSION", 0, points, near, home, False, 0.5) == ("MISSION", 0)
    assert progress("MISSION", 0, points, far, home, False, radius=3.) == ("MISSION", 1)
    assert progress("RTL", 2, points, home, home, False, 3.) == ("LAND", 2)


if __name__ == "__main__":
    test_progress_radius()
