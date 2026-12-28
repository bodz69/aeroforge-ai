import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_go_home_stop():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.go_home import go_home

    def gate(*zones):
        g = Gate([(60., 0., -9.), (60., 60., -9.)], 9., {})
        g.flight.index = 1
        g.zones = list(zones)
        return g

    here, stop = (60., 20., -8.5), (60., 30., -8.5)
    g = gate()
    assert go_home(g, here) == "RTL" and g.flight.way == [], "as before"
    assert go_home(g, here, stop) == "RTL" and g.flight.way == [(60., 30., -9.)]
    # The circle blocks the line from the stop to home, but not the line from here.
    g = gate((30., 15., 2.))
    assert go_home(g, here) == "RTL" and g.flight.way == []
    assert go_home(g, here, stop) == "RTL" and g.flight.way == [(60., 30., -9.), (60., 0., -9.)]
    # And the other way round.
    g = gate((30., 10., 2.))
    assert go_home(g, here) == "RTL" and g.flight.way == [(60., 0., -9.)]
    assert go_home(g, here, stop) == "RTL" and g.flight.way == [(60., 30., -9.)]
    g = gate((0., 0., 5.))
    assert go_home(g, here, stop) == "LAND" and g.flight.way == []


if __name__ == "__main__":
    test_go_home_stop()
