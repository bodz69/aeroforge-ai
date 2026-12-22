import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_delay() -> None:
    from aeroforge.core.fc.delay import delay

    p = dict(FS_LINK_DELAY_S=3, FS_BAT_DELAY_S=1.25, FS_GPS_DELAY_S=2)
    assert [delay(p, k) for k in ("LINK", "BAT", "GPS", "NAV")] == [3, 1.25, 2, 0]
    assert delay({}, "LINK") == 0


if __name__ == "__main__":
    test_delay()
