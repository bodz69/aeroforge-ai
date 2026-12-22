import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from math import dist, hypot
from random import Random

from aeroforge.core.fc.rotation import rotate
from aeroforge.core.sim6.model import rotate as oracle


def test_rotation() -> None:
    rng = Random(173)
    for _ in range(300):
        u = [rng.gauss(0, 1) for _ in range(4)]
        q = tuple(x / hypot(*u) for x in u)
        v = tuple(rng.uniform(-30, 30) for _ in range(3))
        assert dist(rotate(q, v), oracle(q, v)) < 1e-12


if __name__ == "__main__":
    test_rotation()
