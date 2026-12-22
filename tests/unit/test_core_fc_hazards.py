import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_hazards() -> None:
    from aeroforge.core.fc.hazards import hazards

    p = (1.0, 2.0, -30.0)
    assert hazards(True, 26, True, (7, 10), p, 25) == dict(
        LINK=False, BAT=False, GPS=False, NAV=False
    )
    assert hazards(False, 25, False, (-40, 11), p, 25) == dict(
        LINK=True, BAT=True, GPS=True, NAV=False
    )
    assert hazards(True, 40, True, (-5, -6.1), p, 41) == dict(
        LINK=False, BAT=True, GPS=False, NAV=True
    )
    assert hazards(True, 40, True, (1, 2), p, 39) == dict.fromkeys(
        ["LINK", "BAT", "GPS", "NAV"], False
    )


if __name__ == "__main__":
    test_hazards()
