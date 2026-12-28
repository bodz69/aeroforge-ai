import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_hazard_limit():
    from aeroforge.core.fc.hazards import hazards

    p = (1., 2., -30.)
    ok = dict.fromkeys(["LINK", "BAT", "GPS", "NAV"], False)
    assert hazards(True, 40, True, (13., 2.), p, 25) == {**ok, "NAV": True}
    assert hazards(True, 40, True, (13., 2.), p, 25, 15.) == ok
    assert hazards(True, 40, True, (16., 2.), p, 25, 15.) == ok, "exactly the limit is not a fault"
    assert hazards(True, 40, True, (5., 2.), p, 25, far=3.) == {**ok, "NAV": True}
    assert hazards(True, 40, False, (13., 2.), p, 25, 3.) == {**ok, "GPS": True}, "without a fix there is nothing to compare"


if __name__ == "__main__":
    test_hazard_limit()
