import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_names():
    from aeroforge.core.fc.link_name import name

    assert name({"command": "SET_ZONES", "zones": []}) == "SET_ZONES"
    assert name({"command": "REROUTE", "waypoints": [1]}) == "REROUTE"
    for bad in ({"command": "SET_ZONES"}, {"command": "SET_ZONES", "waypoints": []}, {"command": "SET_ZONES", "zones": [], "x": 1}, {"command": "REROUTE"},
                {"command": "REROUTE", "zones": []}, {"command": "REROUTE", "waypoints": [], "zones": []}, {"command": 1}, {}, {"command": "HOLD", "zones": []}, {"command": "NAV"}):
        assert name(bad) == "", bad
    for command in ("ARM", "START", "HOLD", "RTL", "LAND"):
        assert name({"command": command}) == command
    assert name({"command": "UPLOAD_MISSION", "inputs": {}}) == "UPLOAD_MISSION" and name({"command": "UPLOAD_MISSION"}) == "UPLOAD_MISSION"


if __name__ == "__main__":
    test_names()
