import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_gate() -> None:
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.params import default_params

    p = default_params()
    g = Gate([(2.0, 0.0, -8.0)], 8.0, p)
    other = Gate([], 5.0, p)
    health = dict(
        GPS=True, HOME=True, LINK=True, MAG=True, BAT=True, IMU=True, SATS=10, PCT=60
    )
    assert g.arm(health | dict(IMU=False, LINK=False)) == ["ARM_IMU", "ARM_LINK"]
    assert g.flight.mode == "DISARMED"
    assert g.arm(health) == ["MODE_ARMED"] and g.flight.mode == "ARMED"
    assert g.flight.home == (0, 0, -8) and g.flight.points == [(2.0, 0.0, -8.0)]
    assert not g.since and not g.active and g.started == 0 and g.action == "NONE"
    assert g.params == p and g.anchor == (0.0, 0.0, 0.0)
    assert (
        g.since is not other.since
        and g.active is not other.active
        and other.flight.mode == "DISARMED"
    )


if __name__ == "__main__":
    test_gate()
