import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_confirm() -> None:
    from aeroforge.core.fc.confirm import confirm

    p = dict(FS_LINK_DELAY_S=3, FS_GPS_DELAY_S=2, FS_BAT_DELAY_S=1)
    since, active = {}, set()

    def tick(t, link, b, g, n):
        return confirm(t, dict(LINK=link, BAT=b, GPS=g, NAV=n), p, since, active)

    assert tick(1, True, True, True, True) == ["FS_NAV"]
    assert active == {"NAV"}
    assert tick(1.5, False, True, False, True) == []
    assert since == {"BAT": 1, "NAV": 1}
    assert tick(2, True, True, True, False) == ["FS_BAT", "CLEAR_NAV"]
    assert tick(3.99, True, True, True, False) == []
    assert tick(4, True, True, True, False) == ["FS_GPS"]
    assert tick(5, True, False, True, False) == ["FS_LINK", "CLEAR_BAT"]
    assert active == {"GPS", "LINK"}
    assert tick(6, False, False, False, False) == ["CLEAR_LINK", "CLEAR_GPS"]
    assert not since and not active


if __name__ == "__main__":
    test_confirm()
