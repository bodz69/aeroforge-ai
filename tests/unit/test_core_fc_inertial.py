import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_inertial() -> None:
    import math

    from aeroforge.core.fc.inertial import inertial
    from aeroforge.core.fc.memory import Memory

    s = Memory()
    assert inertial(s, (0, 0, 0), (0, 0, -9.80665), 0.01) == (0, 0, 0)
    a = inertial(s, (0.2, -0.1, 0.3), (1, 2, -9.55), 0.05)
    assert (
        math.dist(a, (1.0149443506176161, 2.1065997805734664, 0.28117755346816153))
        < 1e-12
    )
    assert (
        math.dist(
            s.q,
            (
                0.9999575011550185,
                0.004795886973639522,
                -0.002397943486819761,
                0.007499681258662638,
            ),
        )
        < 1e-12
    )
    assert s.p == s.v == [0, 0, 0]


if __name__ == "__main__":
    test_inertial()
