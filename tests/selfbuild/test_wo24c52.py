import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_commands():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_gate import Commands
    from aeroforge.core.params import default_params

    mission = dict(takeoff_alt_m=8, cruise_speed_mps=1, home_tolerance_m=2, waypoints=[dict(north_m=3, east_m=0)])
    g = Gate([(3., 0., -8.)], 8., default_params())
    c = Commands(g, mission)
    health = dict(GPS=True, HOME=True, LINK=True, MAG=True, BAT=True, IMU=True, SATS=10, PCT=60)
    pos = (3., 4., -8.)

    def send(cmd, **extra):
        return c.apply(dict(command=cmd, **extra), 1., health, pos)

    assert not c.started and not c.loaded
    for cmd in ("START", "ARM", "RTL", [], None):
        assert send(cmd) == "LINK_MODE"
    for inp in (None, {}, mission | dict(cruise_speed_mps=True)):
        assert send("UPLOAD_MISSION", inputs=inp) == "LINK_MISSION"
        assert not c.loaded
    assert send("UPLOAD_MISSION", inputs=mission) == "accepted" and c.loaded
    assert send("UPLOAD_MISSION", inputs=mission) == "LINK_MODE"
    health["GPS"] = False
    assert send("ARM") == "ARM_GPS" and g.flight.mode == "DISARMED"
    health["GPS"] = True
    assert send("ARM", params={}) == "LINK_MODE"
    for extra in ({"other": 1}, {"params": {"override": True}}, {"inputs": mission}):
        assert send("ARM", **extra) == "LINK_MODE" and g.flight.mode == "DISARMED"
    assert send("ARM") == "accepted" and g.flight.mode == "ARMED" and not c.started
    assert send("ARM") == "LINK_MODE"
    assert send("START", bogus=2) == "LINK_MODE" and not c.started
    g.flight.mode = "MISSION"
    assert send("LAND") == "LINK_MODE" and g.flight.mode == "MISSION"
    g.flight.mode = "ARMED"
    assert send("START") == "accepted" and c.started
    assert send("START") == "LINK_MODE"
    g.flight.mode = "MISSION"
    for cmd in ("DISARM", "SET_PARAM", "CLEAR_FS", "ARM", "START", "RTL", "UPLOAD_MISSION"):
        assert send(cmd) == "LINK_MODE" and g.flight.mode == "MISSION"
    for cmd in ("HOLD", "RTL", "LAND"):
        assert send(cmd, invalid=0) == "LINK_MODE" and g.flight.mode == "MISSION"
    assert send("LAND") == "accepted" and g.anchor == pos and g.flight.mode == "LAND"
    assert send("DISARM") == "LINK_MODE" and g.flight.mode == "LAND"
    assert send("HOLD") == "LINK_PROTECTED" and g.flight.mode == "LAND"


if __name__ == "__main__":
    test_commands()
