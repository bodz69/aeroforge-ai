"""Accelerated smoke flights. The campaign uses real clocks and the pinned image."""

import math

import pytest

from aeroforge.core.k2 import fly


@pytest.mark.parametrize("name, seed", [("quad_x_2kg", 0), ("hexa_x_8kg", 1)])
def test_windy_mission(name, seed):
    trace = fly(name, seed, (47, 8))
    assert trace.complete and trace.final.landed
    assert max(trace.final.omega) < 2.0
    assert not trace.samples[-1]["armed"]
    assert math.hypot(*trace.final.position[:2]) <= 2
    phases = ["takeoff", "waypoint_1", "waypoint_2", "waypoint_3", "return_to_launch"]
    events = trace.events[1:-1]
    assert [(e["step"], e["state"]) for e in events] == [
        (phase, edge) for phase in phases for edge in ("start", "end")
    ]
    for event, target in zip(
        events[1:8:2], [(0, 0), (20, 0), (20, 20), (0, 20)], strict=True
    ):
        sample = next(s for s in trace.samples if s["sim_s"] == event["sim_s"])
        assert sample["armed"] and sample["in_air"]
        assert abs(sample["rel_alt"] - 8) < 1
        assert math.dist((sample["north"], sample["east"]), target) < 2
    assert any(s["core_mode"] == "RTL" and s["in_air"] for s in trace.samples)
