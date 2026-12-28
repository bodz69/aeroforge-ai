import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_flight_radius():
    from aeroforge.core.fc.flight import Flight

    still, home = (0., 0., 0.), (0., 0., -8.)
    points = [(20., 0., -8.), (0., 20., -8.)]
    for radius, reached in ((0.9, False), (3., True)):
        f = Flight(list(points), 8.)
        assert f.accept == 0.9
        f.accept, f.mode = radius, "MISSION"
        target, _ = f.step((17.5, 0., -8.), still, 0.01)
        assert (f.index, target) == ((1, points[1]) if reached else (0, points[0]))
        f.mode, f.way = "RTL", [(20., 0., -8.)]
        target, _ = f.step((17.5, 0., -8.), still, 0.01)
        assert (f.way, target) == (([], home) if reached else ([(20., 0., -8.)], (20., 0., -8.)))


if __name__ == "__main__":
    test_flight_radius()
