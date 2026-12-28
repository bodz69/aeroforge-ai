import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_path_clear():
    from aeroforge.core.fc.path_clear import path_clear

    path = [(0., 0.), (100., 0.), (100., 80.)]
    assert path_clear(path, []) is True
    assert path_clear(path, [(50., 21., 20.)]) is True, "exactly radius + 1 m is clear"
    assert path_clear(path, [(50., 20.9, 20.)]) is False
    assert path_clear(path, [(50., 40., 10.), (110., 40., 9.5)]) is False, "the second zone blocks the second leg"
    assert path_clear(path, [(50., 40., 10.), (112., 40., 10.)]) is True
    assert path_clear(path, [(100., 95., 14.5)]) is False, "the last point counts"
    assert path_clear([(0., 0.)], [(0., 0., 5.)]) is True, "a single point has no legs"


if __name__ == "__main__":
    test_path_clear()
