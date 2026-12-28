import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_fly_way():
    from aeroforge.core.fc.flight import Flight

    still = (0., 0., 0.)
    f = Flight([(50., 0., -8.), (50., 50., -8.)], 8.)
    f.mode, f.index = "RTL", 1
    first, second = (50., 0., -8.), (20., -10., -8.)
    way = [first, second]
    f.way = way
    assert f.step((50., 30., -8.), still, .01) == (first, [])
    assert f.step((50., 0.95, -8.), still, .01) == (first, []) and f.way == [first, second]
    assert f.step((50., 0.8, -8.), still, .01) == (second, []) and f.way == [second]
    assert way == [first, second], "the caller's list stays as it is"
    assert f.step((40., 0., -8.), still, .01) == (second, []) and f.mode == "RTL"
    assert f.step((20.5, -10., -8.), still, .01) == ((0., 0., -8.), []) and f.way == [] and f.mode == "RTL"
    # Passing home on the way does not end the return.
    f.way = [first]
    assert f.step((0., 0., -8.), still, .01) == (first, []) and f.mode == "RTL"
    f.way = []
    assert f.step((0.2, 0., -8.), still, .01) == ((0., 0., 1.), []) and f.mode == "LAND"
    # Outside a return the list has no effect.
    g = Flight([(50., 0., -8.)], 8.)
    g.mode, g.way = "MISSION", [second]
    assert g.step((10., 0., -8.), still, .01) == ((50., 0., -8.), []) and g.way == [second]


if __name__ == "__main__":
    test_fly_way()
