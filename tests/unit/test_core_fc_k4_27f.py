import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_zone_field():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.params import default_params

    p = default_params()
    g, other = Gate([(1., 2., -3.)], 3., p), Gate([], 3., p)
    assert g.zones == []
    g.zones.append((1., 1., 5.))
    assert other.zones == []
    assert (g.params, g.since, g.active, g.action, g.anchor, g.started, g.hold) == (p, {}, set(), "NONE", (0., 0., 0.), 0., False)
    assert g.flight.points == [(1., 2., -3.)] and g.flight.home == (0., 0., -3.)
    good = dict(GPS=True, HOME=True, LINK=True, MAG=True, BAT=True, IMU=True, SATS=10, PCT=60)
    assert g.arm(good | {"GPS": False}) == ["ARM_GPS"] and g.arm(good) == ["MODE_ARMED"]


if __name__ == "__main__":
    test_zone_field()
