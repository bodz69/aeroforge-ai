import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_monitor_stop():
    import math

    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.monitor import monitor
    from aeroforge.core.params import default_params

    here = (30., 0., -9.)
    for more, brake, anchor in [((), None, 30.), (((3., 0., 0.),), None, 30.), (((9., 0., 0.),), None, 36.75), (((9., 0., 1.),), 3., 43.5)]:
        g = Gate([(60., 0., -9.)], 9., {**default_params(), "FS_BAT_DELAY_S": 0., **({} if brake is None else {"NAV_BRAKE_MPS2": brake})})
        g.flight.mode = "MISSION"
        assert monitor(g, 1., here, True, 90., True, here[:2], *more) == []
        assert monitor(g, 2., here, True, 20., True, here[:2], *more) == ["FS_BAT", "ACTION_LAND"]
        assert math.dist(g.anchor, (anchor, 0., -9.)) < 1e-9, (more, brake, g.anchor)
    old = Gate([(60., 0., -9.)], 9., {k: v for k, v in default_params().items() if k != "NAV_BRAKE_MPS2"} | {"FS_BAT_DELAY_S": 0.})
    old.flight.mode = "MISSION"
    assert monitor(old, 2., here, True, 20., True, here[:2], (9., 0., 0.)) == ["FS_BAT", "ACTION_LAND"] and math.dist(old.anchor, (36.75, 0., -9.)) < 1e-9


if __name__ == "__main__":
    test_monitor_stop()
