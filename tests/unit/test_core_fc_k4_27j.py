import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_read_zones():
    from aeroforge.core.fc.link_zones import read_zones

    def zone(n=10, e=-5.5, r=12):
        return {"north_m": n, "east_m": e, "radius_m": r}

    assert read_zones([]) == []
    got = read_zones([zone(), zone(1.5, 2, 0.5)])
    assert got == [(10., -5.5, 12.), (1.5, 2., 0.5)] and all(type(x) is float for z in got for x in z)
    assert len(read_zones([zone()] * 8)) == 8 and read_zones([zone()] * 9) is None
    for bad in (None, {}, "x", (zone(),), 3, [None], [[1, 2, 3]], [{}], [zone() | {"x": 1}], [{"north_m": 1, "east_m": 2}],
                [zone(r=0)], [zone(r=-1)], [zone(n=True)], [zone(e="3")], [zone(n=float("nan"))], [zone(r=float("inf"))], [zone(), zone(r=None)]):
        assert read_zones(bad) is None, bad


if __name__ == "__main__":
    test_read_zones()
