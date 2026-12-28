import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_zone_numbers():
    from aeroforge.core.fc.link_zones import read_zones

    def zone(n=10, e=-5.5, r=12):
        return {"north_m": n, "east_m": e, "radius_m": r}

    huge = 10 ** 400
    for bad in (zone(huge), zone(-huge), zone(e=huge), zone(r=huge), zone(10001), zone(e=-10000.5), zone(r=10001.0), zone(r=0), zone(r=-1), zone(r=-huge),
                zone(float("nan")), zone(e=float("-inf")), zone(r=float("inf")), zone(True), zone(e="3"), zone(r=None)):
        assert read_zones([bad]) is None and read_zones([zone(), bad]) is None, bad
    assert read_zones([zone(10000, -10000, 10000), zone()]) == [(10000., -10000., 10000.), (10., -5.5, 12.)]
    assert read_zones([]) == [] and read_zones([zone()] * 9) is None and read_zones(None) is None


if __name__ == "__main__":
    test_zone_numbers()
