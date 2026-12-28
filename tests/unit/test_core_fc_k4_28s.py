import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_monitor_fence():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.monitor import monitor
    from aeroforge.core.params import default_params

    g = Gate([(40., 0., -8.)], 8., {**default_params(), "GF_RADIUS_M": 50., "FS_NAV_ERROR_M": 5.})
    g.flight.mode = "MISSION"
    out, inside = (51., 0., -8.), (45., 0., -8.)
    assert monitor(g, 1., out, True, 90., True, out[:2]) == []
    assert monitor(g, 1.4, inside, True, 90., True, inside[:2]) == [], "back inside before 0.5 s"
    assert monitor(g, 2., out, True, 90., True, out[:2]) == []
    assert monitor(g, 2.5, out, True, 90., True, out[:2]) == ["FS_FENCE", "ACTION_RTL"]
    assert g.flight.mode == "RTL" and g.action == "RTL"
    assert monitor(g, 3., inside, True, 90., True, inside[:2]) == ["CLEAR_FENCE"]
    assert monitor(g, 4., inside, True, 90., True, (51., 0.)) == ["FS_NAV", "ACTION_LAND"], "6 m is more than the limit of 5 m"
    far = Gate([(200., 200., -30.)], 30., default_params())
    far.flight.mode = "MISSION"
    assert monitor(far, 9., (200., 200., -30.), True, 90., True, (209., 200.)) == [] and monitor(far, 99., (200., 200., -30.), True, 90., True, (209., 200.)) == []


if __name__ == "__main__":
    test_monitor_fence()
