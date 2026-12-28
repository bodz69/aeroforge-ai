import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_level_comment():
    import math

    from aeroforge.core.fc.level import level

    doc = " ".join((level.__doc__ or "").split())
    assert "residual: The speed error in m/s (residual[0] is north, residual[1] is east)." in doc
    assert "is east, residual[1]" not in doc
    for residual, want in [((0.2, 0.), (1., 0., -0.01, 0.)), ((0., 0.2), (1., 0.01, 0., 0.))]:
        size = math.hypot(*want)
        assert math.dist(level((1., 0., 0., 0.), residual, 0.1), [v / size for v in want]) < 1e-12


if __name__ == "__main__":
    test_level_comment()
