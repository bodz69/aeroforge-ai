import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_monitor() -> None:
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.monitor import monitor
    from aeroforge.core.params import default_params

    g = Gate([], 8.0, default_params())
    p = (11.0, 2.0, -8.0)
    for mode in ("DISARMED", "ARMED", "UNKNOWN"):
        g.flight.mode = mode
        assert monitor(g, 1, p, False, 2.0, True, (50.0, 0.0)) == []
        assert not g.since
    g.flight.mode = "MISSION"
    assert monitor(g, 2, p, True, 20.0, True, p[:2]) == []
    assert monitor(g, 3, p, True, 20.0, True, p[:2]) == ["FS_BAT", "ACTION_LAND"]
    assert monitor(g, 4, p, True, 40.0, True, (41.0, 2.0)) == [
        "CLEAR_BAT",
        "FS_NAV",
        "ACTION_LAND",
    ]


if __name__ == "__main__":
    test_monitor()
