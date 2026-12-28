import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_go_home():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.go_home import go_home

    square = [(100., 0., -9.), (100., 100., -9.), (0., 100., -9.)]
    g = Gate(square, 9., {})
    g.flight.mode, g.flight.index, g.flight.way = "MISSION", 1, [(7., 7., -9.)]
    assert go_home(g, (100., 60., -8.4)) == "RTL" and g.flight.way == [], "straight home, an old way is forgotten"
    g.zones = [(50., 30., 10.)]
    assert go_home(g, (100., 60., -8.4)) == "RTL" and g.flight.way == [(100., 0., -9.)]
    g.flight.index, g.zones = 2, [(45., 50., 10.)]
    assert go_home(g, (90., 100., -9.)) == "RTL" and g.flight.way == [(0., 100., -9.)], "on is shorter than back"
    g.zones = [(50., 50., 60.)]
    assert go_home(g, (100., 60., -8.4)) == "LAND" and g.flight.way == [(0., 100., -9.)]
    assert (g.flight.mode, g.flight.index, g.flight.points, g.action) == ("MISSION", 2, square, "NONE")


if __name__ == "__main__":
    test_go_home()
