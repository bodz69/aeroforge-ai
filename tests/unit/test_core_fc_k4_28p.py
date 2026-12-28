import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_go_home_margin():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.go_home import go_home
    from aeroforge.core.params import default_params

    square = [(100., 0., -9.), (100., 100., -9.), (0., 100., -9.)]
    for new, want, way in [({}, "RTL", []), (dict(NAV_ZONE_MARGIN_M=2.9), "RTL", []), (dict(NAV_ZONE_MARGIN_M=3.1), "RTL", [(100., 100., -9.), (0., 100., -9.)]),
                           (dict(NAV_ZONE_MARGIN_M=90.), "LAND", [])]:
        g = Gate(list(square), 9., {**default_params(), **new})
        g.flight.mode, g.flight.index, g.zones = "MISSION", 1, [(50., 13., 10.)]
        assert go_home(g, (100., 0., -9.)) == want and g.flight.way == way, new
    g = Gate(list(square), 9., {})
    g.flight.index, g.zones = 1, [(50., 10.9, 10.)]
    assert go_home(g, (100., 0., -9.)) == "RTL" and g.flight.way != [], "without the parameter the margin is 1 m"


if __name__ == "__main__":
    test_go_home_margin()
