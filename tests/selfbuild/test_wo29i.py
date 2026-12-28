import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_pilot_stop():
    import math

    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.monitor import monitor
    from aeroforge.core.fc.pilot import fly_step
    from aeroforge.core.params import default_params

    g = Gate([(60., 0., -9.)], 9., {**default_params(), "FS_BAT_DELAY_S": 0.})
    g.flight.mode = "MISSION"
    here, speed = (30., 0., -9.), (9., 0., 0.)
    assert monitor(g, 0.5, here, True, 90., True, here[:2]) == [], "monitor.py stays as it is: velocity is optional"
    assert fly_step(g, 1., here, speed, 0.0025, True, 90., True, here[:2]) == ((60., 0., -9.), [])
    target, ids = fly_step(g, 2., here, speed, 0.0025, True, 20., True, here[:2])
    assert ids == ["FS_BAT", "ACTION_LAND", "MODE_LAND"] and math.dist(target, (36.75, 0., 1.)) < 1e-9
    g = Gate([(60., 0., -9.)], 9., default_params())
    g.flight.mode = "MISSION"
    assert fly_step(g, 1., here, speed, 0.0025, False, 90., True, here[:2])[1] == []
    target, ids = fly_step(g, 4.1, here, speed, 0.0025, False, 90., True, here[:2])
    assert ids == ["FS_LINK", "ACTION_RTL", "MODE_RTL"] and math.dist(target, (36.75, 0., -9.)) < 1e-9, "first the stop"
    target, _ = fly_step(g, 6., (36.5, 0., -9.), (0.2, 0., 0.), 0.0025, False, 90., True, (36.5, 0.))
    assert target == (0., 0., -9.), "then home"


if __name__ == "__main__":
    test_pilot_stop()
