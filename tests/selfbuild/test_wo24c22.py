import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_arm_command():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_arm import arm
    from aeroforge.core.params import default_params

    g = Gate([], 8., default_params())
    h = dict(GPS=True, HOME=True, IMU=True, LINK=True, MAG=True, BAT=True, SATS=12, PCT=90)
    for loaded, started in [(False, False), (False, True), (True, True)]:
        assert arm(g, h, loaded, started) == "LINK_MODE" and g.flight.mode == "DISARMED"
    assert arm(g, h | dict(LINK=False), True, False) == "ARM_LINK" and g.flight.mode == "DISARMED"
    assert arm(g, h, True, False) == "accepted" and g.flight.mode == "ARMED"
    assert arm(g, h, True, False) == "LINK_MODE"


if __name__ == "__main__":
    test_arm_command()
