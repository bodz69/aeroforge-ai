import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_way_home():
    from aeroforge.core.fc.way_home import way_home

    square = [(100., 0.), (100., 100.), (0., 100.)]
    here = (100., 60.)
    assert way_home(here, square, 1, []) == [], "without zones straight home"
    middle = (50., 30., 10.)
    assert way_home(here, square, 1, [middle]) == [(100., 0.)], "back is shorter than on"
    assert way_home((100., 60.), square, 1, [middle, (50., 0., 10.)]) == [(100., 100.), (0., 100.)], "back is blocked too"
    assert way_home(here, square, 1, [middle, (50., 0., 10.), (0., 50., 10.)]) is None
    late = (40., 100.)
    assert way_home(late, square, 2, [(20., 50., 10.)]) == [(0., 100.)]
    assert way_home(late, square, 2, [(20., 50., 10.), (0., 50., 5.)]) == [(100., 100.), (100., 0.)], "last flown corner first"
    assert way_home((50., 0.), square, 0, [(25., 0., 5.)]) == [(100., 0.), (100., 100.), (0., 100.)]
    assert way_home((0., 40.), square, 3, [(0., 20., 5.)]) == [(0., 100.), (100., 100.), (100., 0.)]
    assert way_home((30., 40.), [], 0, []) == [] and way_home((30., 40.), [], 0, [(15., 20., 5.)]) is None
    assert square == [(100., 0.), (100., 100.), (0., 100.)], "the mission is not changed"


if __name__ == "__main__":
    test_way_home()
