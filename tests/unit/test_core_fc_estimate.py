import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_estimate() -> None:
    import math

    from aeroforge.core.fc.estimate import estimate
    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.vehicle import GRAVITY

    s = Memory()
    zero = (0.0,) * 3
    assert estimate(s, zero, (0, 0, -GRAVITY), None, None, 0.01) == zero
    assert not s.initialized
    estimate(s, zero, (0, 0, -GRAVITY), (4, -8, 9, -1, 2, 3), 0.0, 0.01)
    assert s.initialized and math.dist(s.p, (0.08, -0.16, 0.0)) < 1e-12 and s.v == [-0.8, 1.6, 0.0]
    a = estimate(s, (0.2, -0.1, 0.3), (1, 2, -9), None, 5.0, 0.05)
    for got, want in zip(
        (s.q, a, s.p, s.v),
        (
            (
                0.9999575715403117,
                0.004784131461651624,
                -0.002392065730825812,
                0.007499681786552337,
            ),
            (1.0122423613755025, 2.1010929344784985, 0.8310846204530655),
            [0.04126530295171937, -0.07737363383190187, -0.399044252686479],
            [-0.749387881931225, 1.705054646723925, -0.35852887743939205],
        ),
        strict=True,
    ):
        assert math.dist(got, want) < 1e-10, got
    s = Memory()
    estimate(s, zero, (0, 0, -GRAVITY), None, 8.0, 0.01)
    assert s.p[2] == -8 and s.initialized


if __name__ == "__main__":
    test_estimate()
