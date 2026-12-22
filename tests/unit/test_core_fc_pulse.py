import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_pulse() -> None:
    from aeroforge.core.fc.pulse import pulse

    s, a = {}, set()
    assert pulse("NAV", True, 5, 0, s, a) == ["FS_NAV"]
    assert pulse("NAV", True, 6, 0, s, a) == []
    assert pulse("GPS", True, 6, 2, s, a) == []
    assert pulse("GPS", False, 7, 2, s, a) == []
    assert s == {"NAV": 5} and a == {"NAV"}
    assert pulse("GPS", True, 8, 2, s, a) == []
    assert pulse("GPS", True, 9.99, 2, s, a) == []
    assert pulse("GPS", True, 10, 2, s, a) == ["FS_GPS"]
    assert s == {"NAV": 5, "GPS": 8} and a == {"GPS", "NAV"}
    assert pulse("GPS", False, 11, 2, s, a) == ["CLEAR_GPS"]
    assert pulse("GPS", False, 12, 2, s, a) == []
    assert s == {"NAV": 5} and a == {"NAV"}


if __name__ == "__main__":
    test_pulse()
