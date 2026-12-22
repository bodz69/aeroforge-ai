import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_pilot() -> None:
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.pilot import fly_step
    from aeroforge.core.params import default_params

    health = dict(
        GPS=True, HOME=True, LINK=True, MAG=True, BAT=True, IMU=True, SATS=10, PCT=60
    )
    zero = (0.0, 0.0, 0.0)
    p = (11.0, 2.0, -8.0)
    for action in ("HOLD", "LAND", "RTL", "WARN", "NONE"):
        g = Gate(
            [(20.0, 0.0, -8.0)], 8.0, default_params() | dict(FS_LINK_ACTION=action)
        )

        def step(t, point=p, link=False):
            return fly_step(g, t, point, zero, 0.125, link, 80.0, True, point[:2])

        assert step(0) == (zero, [])
        assert g.arm(health) == ["MODE_ARMED"]
        assert step(0.1, zero, True) == ((0, 0, -8), ["MODE_TAKEOFF"])
        assert step(0.2, (0.0, 0.0, -8.0), True) == ((20, 0, -8), ["MODE_MISSION"])
        assert step(1) == ((20, 0, -8), [])
        assert step(3.99) == ((20, 0, -8), [])
        target, ids = step(4)
        expected = ["FS_LINK", "ACTION_" + action]
        if action in ("HOLD", "LAND", "RTL"):
            expected.append("MODE_" + action)
        assert ids == expected
        assert target == {"HOLD": p, "RTL": (0, 0, -8), "LAND": (11, 2, 1)}.get(
            action, (20, 0, -8)
        )
        assert step(5, link=True)[1] == ["CLEAR_LINK"]
        assert g.action == action
        assert step(6, link=True)[1] == []


if __name__ == "__main__":
    test_pilot()
