import math
from collections import Counter

import pytest

import scripts.k4_incidents as campaign
from aeroforge.application.ground import remaining_clear, xy
from scripts.k4_incidents import HOME, Incident, answer, clear, population


# 762301 has a waypoint 2.7 m from the new circle, 910301 a draw that needs six points.
@pytest.mark.parametrize("seed", [campaign.SEED, 762301, 910301])
def test_matched_draws_and_scripted_routes(seed, monkeypatch):
    monkeypatch.setattr(campaign, "SEED", seed)
    data = list(population(20))
    assert len({d["experiment_id"] for d in data}) == 200
    groups = Counter()
    for d in data:
        f = Incident(d["inputs"], d["incident"], d["zones"])
        mark = f.lengths[-1] * f.fraction
        i = next(i for i, x in enumerate(f.lengths[1:]) if x > mark)
        here = f.interpolate(
            i, (mark - f.lengths[i]) / (f.lengths[i + 1] - f.lengths[i])
        )
        groups[d["simulator"]["vehicle_id"], f.kind, clear(here, HOME, d["zones"])] += 1
        assert 1 <= len(d["zones"]) <= 3
        # The vehicle hovers up to 9 m further on.
        for ahead in (0, 3, 6, 9) if f.zone else ():
            s = min(mark + ahead, f.lengths[i + 1])
            place = f.interpolate(
                i, (s - f.lengths[i]) / (f.lengths[i + 1] - f.lengths[i])
            )
            request = dict(
                north_m=place[0],
                east_m=place[1],
                waypoints=d["inputs"]["waypoints"][i:],
                zones=d["zones"] + [f.zone],
            )
            reply = answer(request)
            assert reply["latency_s"] == 120
            if reply["command"] == "REROUTE":
                assert 1 <= len(reply["waypoints"]) <= 5
                assert remaining_clear(request | reply)
            else:
                # Only right if the new circle covers every waypoint that is left.
                assert all(
                    math.dist(xy(w), xy(f.zone)) < f.zone["radius_m"] + 2
                    for w in request["waypoints"]
                )
    assert len(groups) == 20 and set(groups.values()) == {10}
