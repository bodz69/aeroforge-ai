import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_commands():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_gate import Commands
    from aeroforge.core.params import default_params

    inputs = dict(takeoff_alt_m=9, cruise_speed_mps=5, home_tolerance_m=1, waypoints=[dict(north_m=100, east_m=0)])
    health = dict(GPS=True, HOME=True, LINK=True, MAG=True, BAT=True, IMU=True, SATS=10, PCT=60)
    here = (60., 0., -9.)
    g = Gate([(100., 0., -9.)], 9., default_params())
    c = Commands(g, inputs)

    def send(command, **extra):
        return c.apply(dict(command=command, **extra), 5., health, here)

    zone, point = dict(north_m=30, east_m=0, radius_m=10), dict(north_m=60, east_m=50)
    assert send("SET_ZONES", zones=[zone]) == "LINK_MODE" and g.zones == []
    assert send("UPLOAD_MISSION", inputs=inputs) == "accepted"
    assert send("SET_ZONES", zones=[zone]) == "accepted" and g.zones == [(30., 0., 10.)]
    assert send("SET_ZONES", zones=[{}]) == "LINK_MISSION" and g.zones == [(30., 0., 10.)]
    assert send("REROUTE", waypoints=[point]) == "LINK_MODE" and send("REROUTE", waypoints=[]) == "LINK_MODE" and send("HOLD") == "LINK_MODE"
    assert send("ARM") == "accepted" and send("START") == "accepted"
    g.flight.mode = "MISSION"
    assert send("REROUTE", waypoints=[point]) == "LINK_MODE" and g.flight.points == [(100., 0., -9.)]
    assert send("HOLD") == "accepted" and send("SET_ZONES", zones=[]) == "accepted" and g.zones == [] and g.hold is True
    assert send("REROUTE", waypoints=[]) == "LINK_MISSION" and g.flight.mode == "HOLD"
    assert send("REROUTE", waypoints=[point]) == "accepted" and g.flight.mode == "MISSION" and g.flight.points == [(60., 50., -9.)]
    assert send("SET_ZONES", zones=[zone]) == "accepted" and send("RTL") == "accepted" and g.flight.mode == "RTL"
    assert g.flight.way == [(60., 50., -9.)], "straight home crosses the zone"
    assert send("JUMP") == "LINK_MODE"
    g.action = "LAND"
    assert send("REROUTE", waypoints=[point]) == "LINK_PROTECTED" and send("SET_ZONES", zones=[]) == "accepted"


if __name__ == "__main__":
    test_commands()
