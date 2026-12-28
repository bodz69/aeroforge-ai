import math
from random import Random

from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.application.uav_admission import AdmissionRejected
from aeroforge.core_runner_v3.incidents import Incident


def test_trigger_fraction_on_2000_admitted_routes():
    rng = Random(2042)
    n = 0
    base = proposal("property", {})
    while n < 2000:
        mission = dict(
            takeoff_alt_m=rng.uniform(2, 30),
            cruise_speed_mps=rng.uniform(1, 10),
            home_tolerance_m=1,
            waypoints=[
                dict(north_m=rng.uniform(-200, 200), east_m=rng.uniform(-200, 200))
                for _ in range(rng.randint(1, 5))
            ],
        )
        choice = dict(
            kind=rng.choice(["LINK_LOSS", "GPS_LOSS", "GPS_GLITCH", "BATTERY_DROP"]),
            seed=n,
        )
        try:
            admit(dict(base, inputs=mission, incident=choice))
        except AdmissionRejected:
            continue
        fault = Incident(mission, choice, [])
        assert 0.25 <= fault.fraction <= 0.60
        d = fault.lengths[-1] * fault.fraction
        i = next(i for i, x in enumerate(fault.lengths[1:]) if x >= d)
        a, b = fault.route[i : i + 2]

        def at(delta):
            f = (d + delta - fault.lengths[i]) / math.dist(a, b)
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)

        assert not fault.trigger(1.0, at(-1e-7), i)
        assert fault.trigger(2.0, at(1e-7), i)
        assert not fault.trigger(3.0, b, i)
        n += 1
