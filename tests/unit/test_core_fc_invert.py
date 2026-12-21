"""Exam WO1c (matrix inverse). Plain python or pytest."""

import copy
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


def test_inverse_and_singular() -> None:
    from aeroforge.core.fc.linalg import invert

    rng = random.Random(3)
    for size in (1, 2, 4, 6):
        for _ in range(30):
            m = [[rng.uniform(-1, 1) + (5.0 if i == j else 0.0) for j in range(size)] for i in range(size)]
            if size >= 2:
                m[0], m[1] = m[1], m[0]  # needs pivoting
            original = copy.deepcopy(m)
            inv = invert(m)
            assert m == original, "input was modified"
            prod = _mul(m, inv)
            for i in range(size):
                for j in range(size):
                    assert abs(prod[i][j] - (1.0 if i == j else 0.0)) < 1e-9, prod
    tiny = [[1e-13 * (5.0 if i == j else 0.5) for j in range(4)] for i in range(4)]
    prod = _mul(tiny, invert(tiny))
    for i in range(4):
        for j in range(4):
            assert abs(prod[i][j] - (1.0 if i == j else 0.0)) < 1e-9, "relative pivot threshold required"
    for singular in ([[0.0]], [[0.0, 0.0], [0.0, 0.0]], [[1.0, 2.0], [2.0, 4.0]], [[1e-13, 0.0], [0.0, 1e-26]]):
        try:
            invert(singular)
        except ValueError as exc:
            assert str(exc) == "singular matrix"
        else:
            raise AssertionError(f"singular matrix must raise ValueError: {singular}")
    assert invert([[1.0, 0.0], [0.0, 1e-12]]) == [[1.0, 0.0], [0.0, 1e12]]


if __name__ == "__main__":
    test_inverse_and_singular()
    print("WO1c acceptance: PASS")
