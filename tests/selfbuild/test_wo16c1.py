import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_edges() -> None:
    from itertools import product

    from aeroforge.core.fc.edges import edges

    for a, b in product([None, "takeoff", "waypoint_2", "return_to_launch"], repeat=2):
        expected = []
        if a != b:
            if a:
                expected.append((a, "end"))
            if b:
                expected.append((b, "start"))
        assert edges(a, b) == expected


if __name__ == "__main__":
    test_edges()
