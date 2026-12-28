import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_hold_field():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.params import default_params

    p = default_params()
    g = Gate([(1., 2., -3.)], 3., p)
    assert g.hold is False
    assert (g.params, g.since, g.active, g.action, g.anchor, g.started) == (p, {}, set(), "NONE", (0., 0., 0.), 0.)
    assert g.flight.points == [(1., 2., -3.)] and g.flight.home == (0., 0., -3.) and g.flight.mode == "DISARMED"
    good = dict(GPS=True, HOME=True, LINK=True, MAG=True, BAT=True, IMU=True, SATS=10, PCT=60)
    assert g.arm(good | {"GPS": False}) == ["ARM_GPS"] and g.flight.mode == "DISARMED"
    assert g.arm(good) == ["MODE_ARMED"] and g.flight.mode == "ARMED" and g.hold is False


if __name__ == "__main__":
    test_hold_field()
