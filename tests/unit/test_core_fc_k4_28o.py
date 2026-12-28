import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_way_margin():
    from aeroforge.core.fc.way_home import way_home

    square = [(100., 0.), (100., 100.), (0., 100.)]
    # Straight home from (100, 0) is the line east = 0. The zone lies 3 m from its edge.
    zone = (50., 13., 10.)
    assert way_home((100., 0.), square, 1, [zone]) == []
    assert way_home((100., 0.), square, 1, [zone], 2.9) == []
    assert way_home((100., 0.), square, 1, [zone], margin=3.1) == [(100., 100.), (0., 100.)]
    assert way_home((100., 0.), square, 1, [zone, (100., 50., 10.)], 5.) is None


if __name__ == "__main__":
    test_way_margin()
