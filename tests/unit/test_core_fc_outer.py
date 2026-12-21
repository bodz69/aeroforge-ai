import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_outer() -> None:
    import math

    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.fc.outer import outer
    from aeroforge.core.vehicle import GRAVITY

    s = Memory()
    goal = (20.0, -10.0, -8.0)
    q, force = outer(s, goal, (0, 0, 0), 2, 0.1)
    assert q == (1, 0, 0, 0) and force == 2 * GRAVITY
    s.initialized = True
    s.v[:] = [1, 0.2, -0.5]
    s.p[:] = [1, -9, 0]
    for target, expected in zip(
        (goal, (-30, 5, 4)),
        [
            (
                0.9923223263395058,
                -0.04293571375279039,
                -0.11598674550434512,
                0.0,
                91.88832115040518,
                0.05,
                -0.018750000000000003,
                -0.025,
            ),
            (
                0.9416553283127611,
                0.19396417949118935,
                0.2750693362308779,
                0.0,
                81.16731881638077,
                -0.05,
                0.05124999999999999,
                0.012500000000000004,
            ),
        ],
        strict=True,
    ):
        q, force = outer(s, target, (0.2, -0.5, 0.1), 8, 0.1)
        assert math.dist((*q, force, *s.vi), expected) < 1e-10


if __name__ == "__main__":
    test_outer()
