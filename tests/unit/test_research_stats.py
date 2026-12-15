import pytest

from aeroforge.research.stats import mcnemar_exact, wilson_ci


@pytest.mark.parametrize(("k", "n", "expected"), [
    (0, 10, (0, 0.27754)), (10, 10, (0.72246, 1)), (5, 10, (0.23659, 0.76341)),
    (80, 100, (0.71117, 0.86663)),
])
def test_wilson(k, n, expected):
    assert wilson_ci(k, n) == pytest.approx(expected, abs=1e-5)


@pytest.mark.parametrize(("b", "c", "p"), [
    (0, 0, 1), (3, 3, 1), (3, 4, 1), (0, 5, 0.0625), (1, 9, 22/1024), (8, 2, 112/1024),
])
def test_mcnemar(b, c, p):
    assert mcnemar_exact(b, c) == mcnemar_exact(c, b) == p


def test_invalid_counts():
    with pytest.raises(ValueError):
        wilson_ci(0, 0)
    with pytest.raises(ValueError):
        wilson_ci(4, 3)
    with pytest.raises(ValueError):
        mcnemar_exact(-1, 3)
