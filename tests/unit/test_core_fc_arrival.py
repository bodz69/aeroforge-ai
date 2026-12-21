import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_arrival() -> None:
    from aeroforge.core.fc.arrival import arrival

    h = (0, 0, 0)
    assert arrival((0, 0, 0.4), h) == (True, True)
    assert arrival((0, 0, -0.41), h) == (False, True)
    assert arrival((0.5, 0.5, 0.3), h) == (True, False)
    assert arrival((3, 7.75, -8), (3, 7, -8)) == (True, True)
    assert arrival((3, 7, -9), (3, 7, -8)) == (False, False)


if __name__ == "__main__":
    test_arrival()
