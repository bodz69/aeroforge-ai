"""Binomial intervals and exact paired tests."""

from math import sqrt


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not 0 <= k <= n or n == 0 or z <= 0:
        raise ValueError("Expected 0 <= k <= n, positive n and positive z")
    p = k / n
    denominator = n + z * z
    center = (k + z * z / 2) / denominator
    radius = z * sqrt(n * p * (1 - p) + z * z / 4) / denominator
    return (0.0 if k == 0 else center - radius, 1.0 if k == n else center + radius)


def mcnemar_exact(b: int, c: int) -> float:
    """Twice the smaller binomial tail conditional on the discordant pairs."""
    if min(b, c) < 0:
        raise ValueError("Discordant counts must be nonnegative")
    n = b + c
    coefficient = tail = 1
    for i in range(1, min(b, c) + 1):
        coefficient = coefficient * (n - i + 1) // i
        tail += coefficient
    return min(1.0, (2 * tail) / (1 << n))
