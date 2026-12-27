import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_numbers():
    from aeroforge.core.fc.link_numbers import numbers

    assert numbers(1, 0, 0) and numbers(1, 100, 0.4)
    for bad in (True, False, None, "1", [], {}, -1, float("inf"), float("nan")):
        assert not numbers(bad, 1, 1)
        assert not numbers(1, bad, 1)
        assert not numbers(1, 1, bad)
    assert not numbers(1., 0, 0) and not numbers(1, 1., 0)
    assert not numbers(0, 0, 0) and not numbers(2, 0, 0)


if __name__ == "__main__":
    test_numbers()
