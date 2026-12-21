"""Declarative mode transitions."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_modes() -> None:
    from aeroforge.core.fc.modes import TRANSITIONS, can_transition

    paths = [
        "DISARMED ARMED TAKEOFF MISSION HOLD RTL LAND DISARMED",
        "ARMED DISARMED", "TAKEOFF NAV HOLD MISSION LAND", "HOLD NAV LAND",
        "TAKEOFF HOLD LAND", "TAKEOFF LAND",
    ]
    edges = set()
    for path in paths:
        states = path.split()
        edges.update(zip(states, states[1:], strict=False))
    names = {a for a, _ in edges}
    assert isinstance(TRANSITIONS, dict) and set(TRANSITIONS) == names
    for a in names | {"UNKNOWN", ""}:
        for b in names | {"UNKNOWN", ""}:
            assert can_transition(a, b) is ((a, b) in edges), (a, b)
        if a in names:
            assert isinstance(TRANSITIONS[a], tuple)
            assert set(TRANSITIONS[a]) == {b for src, b in edges if a == src}


if __name__ == "__main__":
    test_modes()
    print("WO11 acceptance: PASS")
