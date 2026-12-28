import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_fence():
    from aeroforge.core.fc.fence import breached
    from aeroforge.core.params import default_params

    p = {**default_params(), "GF_RADIUS_M": 50., "GF_CEILING_M": 20.}
    for position, want in [((0., 0., 0.), False), ((30., 40., -20.), False), ((30.1, 40., -5.), True), ((-30., -40.1, -5.), True), ((0., 0., -20.1), True),
                           ((49.9, 0., 3.), False)]:
        assert breached(p, position) is want, position
        assert breached({**p, "GF_ENABLE": False}, position) is False
    assert breached(default_params(), (200., 200., -33.)) is False and breached({}, (900., 0., -900.)) is False


if __name__ == "__main__":
    test_fence()
