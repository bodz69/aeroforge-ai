import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_frame() -> None:
    from aeroforge.core.fc.frame import frame
    from aeroforge.core.sim6.sensors import Reading

    assert frame([]) == {}
    g = Reading(0, "gyro", (0.1, 0.2, 0.3))
    fix = (1, 2, 3, 4, 5, 6)
    assert frame([g, Reading(0, "gps", fix, fix=False)]) == {"gyro": g.values}
    assert frame([Reading(0, "gps", fix, fix=True), Reading(0, "baro", (0,))]) == {
        "gps": fix,
        "baro": (0,),
    }


if __name__ == "__main__":
    test_frame()
