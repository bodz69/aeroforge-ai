import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_cross() -> None:
    from aeroforge.core.fc.cross import cross

    assert cross((1, 2, 3), (4, 5, 6)) == (-3, 6, -3)
    assert cross((0, 1, 0), (0, 0, 1)) == (1, 0, 0)
    assert cross((0, -2, 0.5), (3, 4, 1)) == (-4, 1.5, 6)
    assert cross((1, 0, 0), (0, -1, 0)) == (0, 0, -1)


if __name__ == "__main__":
    test_cross()
