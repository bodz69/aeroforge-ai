"""Replayable, independent state and priority oracles for the K3 pilot."""

from random import Random

from aeroforge.core.fc.mode_table import TRANSITIONS
from aeroforge.core.fc.override import EMERGENCY
from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.pilot import fly_step
from aeroforge.core.params import default_params, verified_json

RANK = ("NONE", "WARN", "HOLD", "RTL", "LAND")
OK = dict(
    GPS=True, HOME=True, LINK=True, IMU=True, MAG=True, BAT=True, SATS=12, PCT=100
)
KINDS = ("LINK", "BAT", "GPS", "NAV")


def test_pilot_sequences() -> None:
    rng = Random(20261222)
    ids = verified_json("messages.v1.json")["messages"]
    defaults = default_params()
    seen = set()
    for run in range(10_000):
        config = defaults.copy()
        rules = {k: rng.choice(RANK) for k in KINDS}
        delays = {k: 0 if k == "NAV" else rng.choice((0, 0.25, 0.75)) for k in KINDS}
        for k in KINDS:
            config[f"FS_{k}_ACTION"] = rules[k]
            if k != "NAV":
                config[f"FS_{k}_DELAY_S"] = delays[k]
        g = Gate([(20.0, 0.0, -8.0)], 8.0, config)
        f = g.flight
        health = OK.copy()
        allowed = run % 5 != 0
        if not allowed:
            health[rng.choice(tuple(OK))] = 0
        result = g.arm(health)
        assert set(result) <= ids.keys()
        assert f.mode == ("ARMED" if allowed else "DISARMED")
        highest = 0
        streak = dict.fromkeys(KINDS, 0)
        terminated = False
        for i in range(24):
            before = f.mode
            # Supply estimated flight events, including touchdown, missed arrivals
            # and reacquisition. No simulator truth enters the pilot.
            p = rng.choice(
                [(0.0, 0.0, -8.0), (20.0, 0.0, -8.0), (8.0, 3.0, -4.0), (0.0, 0.0, 0.0)]
            )
            fix = rng.random() > 0.23
            faults = dict(
                LINK=rng.random() < 0.24,
                BAT=rng.random() < 0.16,
                GPS=not fix,
                NAV=fix and rng.random() < 0.12,
            )
            gps = (p[0] + (15.0 if faults["NAV"] else 0.0), p[1])
            if before in EMERGENCY:
                for k, failed in faults.items():
                    streak[k] = streak[k] + 1 if failed else 0
                    if (streak[k] - 1) * 0.25 >= delays[k]:
                        highest = max(highest, RANK.index(rules[k]))
            _, messages = fly_step(
                g,
                i * 0.25,
                p,
                (0.0, 0.0, 0.0),
                0.25,
                not faults["LINK"],
                10.0 if faults["BAT"] else 90.0,
                fix,
                gps,
            )
            after = f.mode
            assert set(messages) <= ids.keys()
            assert RANK.index(g.action) == highest
            assert (
                before == after
                or after in TRANSITIONS[before]
                or after in EMERGENCY.get(before, ())
            )
            if not allowed or terminated:
                assert after == "DISARMED"
            if before != after:
                assert "MODE_" + after in messages
            if before != "DISARMED" and after == "DISARMED":
                assert before == "LAND" and p[2] == 0
                terminated = True
            if highest >= 2 and after != "DISARMED":
                assert after in (RANK[highest], "LAND")
                seen.add(g.action)
    assert seen == {"HOLD", "RTL", "LAND"}


def test_every_airborne_phase_can_be_preempted() -> None:
    pos = (13.0, 5.0, -8.0)
    for phase in EMERGENCY:
        for action, target in {
            "HOLD": pos,
            "RTL": (0.0, 0.0, -8.0),
            "LAND": (13.0, 5.0, 1.0),
        }.items():
            g = Gate(
                [(20.0, 0.0, -8.0)], 8.0, default_params() | {"FS_NAV_ACTION": action}
            )
            assert g.arm(OK) == ["MODE_ARMED"]
            g.flight.mode = phase
            command, events = fly_step(
                g, 1.0, pos, (0.0, 0.0, 0.0), 0.01, True, 100.0, True, (30.0, 5.0)
            )
            assert g.flight.mode == action and command == target
            assert events[:2] == ["FS_NAV", "ACTION_" + action]
