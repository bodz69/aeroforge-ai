import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_operator_hold():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.guidance import guidance
    from aeroforge.core.params import default_params

    here, still, route = (12., 5., -8.), (0., 0., 0.), [(20., 0., -8.)]

    def held(action):
        g = Gate(route, 8., default_params())
        g.hold, g.flight.mode, g.action, g.anchor, g.started = True, "HOLD", action, here, 3.
        return g

    for action in ("NONE", "WARN"):
        g = held(action)
        for t in (3., 9., 60., 600.):
            assert guidance(g, t, (11., 4., -7.), still, 0.1) == here
            assert (g.flight.mode, g.action, g.hold) == ("HOLD", action, True)
    # A protective hold keeps its time limit, also when the operator had asked to hold before.
    g = held("HOLD")
    assert guidance(g, 8.9, here, still, 0.1) == here and g.flight.mode == "HOLD"
    assert guidance(g, 9.1, here, still, 0.1) == (12., 5., 1.) and g.flight.mode == "LAND"
    # Leaving the hold follows the normal return and landing.
    g = held("NONE")
    g.flight.mode, g.hold = "RTL", False
    assert guidance(g, 20, here, still, 0.1) == (0., 0., -8.)
    assert guidance(g, 21, (0., 0., -8.), still, 0.1) == (0., 0., 1.) and g.flight.mode == "LAND"
    # Without an operator hold the end of the mission still passes through HOLD into the return.
    g = Gate(route, 8., default_params())
    g.flight.mode = "HOLD"
    assert guidance(g, 5, (20., 0., -8.), still, 0.1) == (0., 0., -8.) and g.flight.mode == "RTL"
    g = Gate(route, 8., default_params())
    g.flight.mode = "MISSION"
    assert guidance(g, 5, here, still, 0.1) == (20., 0., -8.)


def test_commands_in_flight():
    """Closed loop with a point that moves towards the target at 5 m/s at most."""
    import math

    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.link_gate import Commands
    from aeroforge.core.fc.pilot import fly_step
    from aeroforge.core.params import default_params

    mission = dict(takeoff_alt_m=8, cruise_speed_mps=5, home_tolerance_m=2, waypoints=[dict(north_m=60, east_m=0)])
    health = dict(GPS=True, HOME=True, LINK=True, MAG=True, BAT=True, IMU=True, SATS=10, PCT=60)

    def fly(plan):
        g = Gate([(60., 0., -8.)], 8., default_params())
        c = Commands(g, mission)
        p, v, pct, fix = (0., 0., 0.), (0., 0., 0.), 60., True
        for body in (dict(command="UPLOAD_MISSION", inputs=mission), dict(command="ARM"), dict(command="START")):
            assert c.apply(body, 0., health, p) == "accepted"
        replies, path = [], []
        for i in range(1, 3000):
            t = i / 10
            what = plan.get(t)
            if what == "BATTERY":
                pct = 10.
            elif what == "GPS":
                fix = False
            elif what:
                replies.append(c.apply(dict(command=what), t, health, p))
            target, _ = fly_step(g, t, p, v, 0.1, True, pct, fix, (p[0], p[1]))
            gap = math.dist(target, p)
            scale = min(1., 0.5 / gap) if gap else 0.
            new = [a + scale * (b - a) for a, b in zip(p, target, strict=True)]
            new[2] = min(new[2], 0.)
            v = tuple((a - b) / 0.1 for a, b in zip(new, p, strict=True))
            p = tuple(new)
            path.append((t, *p))
            if g.flight.mode == "DISARMED":
                return replies, path
        raise AssertionError("never landed")

    def spread(path, start, end):
        inside = [q[1:] for q in path if start <= q[0] <= end]
        return max(math.dist(a, inside[0]) for a in inside)

    replies, path = fly({})
    assert max(q[1] for q in path) > 59 and math.dist(path[-1][1:], (0, 0, 0)) < 1
    replies, path = fly({6.: "HOLD", 60.: "RTL"})
    assert replies == ["accepted", "accepted"] and spread(path, 7, 60) < 0.6
    assert max(q[1] for q in path) < 40 and math.dist(path[-1][1:], (0, 0, 0)) < 1
    replies, path = fly({6.: "RTL"})
    assert replies == ["accepted"] and max(q[1] for q in path) < 40 and math.dist(path[-1][1:], (0, 0, 0)) < 1
    replies, path = fly({6.: "HOLD", 20.: "LAND", 20.5: "RTL"})
    assert replies == ["accepted", "accepted", "LINK_PROTECTED"]
    assert 10 < path[-1][1] < 40 and path[-1][3] == 0 and spread(path, 7, 20) < 0.6
    # Protection still wins over an operator hold, and only LAND can follow it.
    replies, path = fly({6.: "HOLD", 20.: "BATTERY", 22.: "RTL"})
    assert replies == ["accepted", "LINK_PROTECTED"] and path[-1][0] < 40 and path[-1][1] > 10
    replies, path = fly({6.: "HOLD", 20.: "GPS", 24.: "RTL", 25.: "LAND"})
    assert replies == ["accepted", "LINK_PROTECTED", "accepted"] and path[-1][0] < 30 and path[-1][1] > 10


if __name__ == "__main__":
    test_operator_hold()
    test_commands_in_flight()
