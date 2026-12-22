import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_triggered() -> None:
    from aeroforge.core.fc.triggered import triggered

    assert triggered([]) is False
    assert triggered(["CLEAR_BAT", "NOT_FS_GPS"]) is False
    m = ["CLEAR_NAV", "FS_GPS", "FS_LINK"]
    assert triggered(m) is True and len(m) == 3
    assert triggered(["FS_BAT", "CLEAR_NAV"]) is True


if __name__ == "__main__":
    test_triggered()
