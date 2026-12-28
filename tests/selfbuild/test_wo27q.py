import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_route_numbers():
    from aeroforge.core.fc.link_route import read_route

    def point(n=10, e=-5.5):
        return {"north_m": n, "east_m": e}

    huge = 10 ** 400
    for bad in (point(huge), point(-huge), point(e=huge), point(e=-huge), point(200.1), point(e=-201), point(float("nan")), point(e=float("nan")),
                point(float("inf")), point(e=float("-inf")), point(True), point(e="3"), point(None)):
        assert read_route([bad]) is None and read_route([point(), bad]) is None, bad
    assert read_route([point(200, -200), point()]) == [(200., -200.), (10., -5.5)]
    assert read_route([]) is None and read_route([point()] * 6) is None and read_route({}) is None


if __name__ == "__main__":
    test_route_numbers()
