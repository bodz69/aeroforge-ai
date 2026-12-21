import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_inner() -> None:
    import math

    from aeroforge.core.fc.inner import inner
    from aeroforge.core.fc.memory import Memory

    s = Memory()
    s.q = (0.8, 0, 0.6, 0)
    for rate, expected in zip(
        ((0.2, 0, -0.1), (-0.4, 0.1, 0.7)),
        [
            (
                -1.940816,
                -1.7294400000000003,
                2.8751940000000005,
                -0.001616,
                -0.0014399999999999999,
                0.0023940000000000007,
            ),
            (
                -1.654192,
                -1.7909300000000004,
                2.012868000000001,
                -0.002992,
                -0.00293,
                0.004068000000000001,
            ),
        ],
        strict=True,
    ):
        torques = inner(s, (0.6, 0, 0, 0.8), rate, (0.04, 0.05, 0.09), 0.01)
        assert isinstance(torques, tuple) and s.previous == rate
        assert math.dist((*torques, *s.ri), expected) < 1e-10


if __name__ == "__main__":
    test_inner()
