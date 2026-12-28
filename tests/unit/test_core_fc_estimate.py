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
    a = estimate(s, (0.2, -0.1, 0.3), (1, 2, -9.55), None, 5.0, 0.05)
    for got, want in zip(
        (s.q, a, s.p, s.v),
        (
            (
                0.9999575011550185,
                0.004795886973639522,
                -0.002397943486819761,
                0.007499681258662638,
            ),
            (1.0149443506176161, 2.1065997805734664, 0.28117755346816153),
            [0.04126868043827201, -0.07736675027428315, -0.3996766458135116],
            [-0.7492527824691192, 1.7053299890286735, -0.3859692400819387],
        ),
        strict=True,
    ):
        assert math.dist(got, want) < 1e-10, got
    s = Memory()
    estimate(s, zero, (0, 0, -GRAVITY), None, 8.0, 0.01)
    assert s.p[2] == -8 and s.initialized


if __name__ == "__main__":
    test_estimate()
