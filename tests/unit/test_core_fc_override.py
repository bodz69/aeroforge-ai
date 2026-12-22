import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_override() -> None:
    from aeroforge.core.fc.override import override, EMERGENCY

    air = "TAKEOFF MISSION NAV HOLD RTL LAND".split()
    assert set(EMERGENCY) == set(air)
    for m in air + ["ARMED", "DISARMED", "unknown"]:
        if m in air:
            assert set(EMERGENCY[m]) == {"HOLD", "RTL", "LAND"}
        for a in ["NONE", "WARN", "HOLD", "RTL", "LAND", "DISARMED", ""]:
            assert override(m, a) == (
                a if m in air and a in ("HOLD", "RTL", "LAND") else m
            )


if __name__ == "__main__":
    test_override()
