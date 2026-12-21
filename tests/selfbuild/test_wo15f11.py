import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_triple() -> None:
    from aeroforge.core.fc.triple import triple

    assert triple((1, 2, 3, 4)) == (1, 2, 3)
    assert triple((-9.8, 0, 0.1)) == (-9.8, 0, 0.1)


if __name__ == "__main__":
    test_triple()
