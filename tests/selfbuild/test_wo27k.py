import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_read_route():
    from aeroforge.core.fc.link_route import read_route

    def point(n=10, e=-5.5):
        return {"north_m": n, "east_m": e}

    got = read_route([point(), point(200, -200)])
    assert got == [(10., -5.5), (200., -200.)] and all(type(x) is float for p in got for x in p)
    assert len(read_route([point()] * 5)) == 5 and read_route([point()] * 6) is None
    for bad in (None, {}, "x", (point(),), 3, [], [None], [[1, 2]], [{}], [point() | {"x": 1}], [{"north_m": 1}], [point(200.1)], [point(0, -201)],
                [point(n=True)], [point(e="3")], [point(n=float("nan"))], [point(e=float("-inf"))], [point(), point(n=None)]):
        assert read_route(bad) is None, bad


if __name__ == "__main__":
    test_read_route()
