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


def test_airspace_2000_admitted_routes():
    from aeroforge.verification.uav_verifier_v3 import path_home, planned_zone

    rng = Random(411)
    base = proposal("property", {})
    n = 0
    while n < 2000:
        mission = dict(
            takeoff_alt_m=rng.uniform(2, 25),
            cruise_speed_mps=rng.uniform(4, 10),
            home_tolerance_m=1,
            waypoints=[
                dict(north_m=rng.uniform(-170, 170), east_m=rng.uniform(-170, 170))
                for _ in range(rng.randint(2, 4))
            ],
        )
        choice = dict(kind="NEW_ZONE", seed=n)
        zones = [
            dict(
                north_m=rng.uniform(-160, 160),
                east_m=rng.uniform(-160, 160),
                radius_m=rng.uniform(3, 15),
            )
        ]
        data = dict(base, inputs=mission, incident=choice, zones=zones)
        try:
            admit(data)
            f = Incident(mission, choice, zones)
        except (AdmissionRejected, ValueError):
            continue
        assert 0.25 <= f.fraction <= 0.60
        assert planned_zone(data, f.route) == (f.seed, f.zone)
        d = f.fraction * f.lengths[-1]
        i = next(i for i, x in enumerate(f.lengths[1:]) if x > d)
        here = f.interpolate(
            i, (d + 1e-6 - f.lengths[i]) / (f.lengths[i + 1] - f.lengths[i])
        )
        assert f.trigger(1.0, here, i)
        z = f.record["zone"]
        centre = z["north_m"], z["east_m"]
        assert (centre in f.route) == bool(n % 2)
        assert math.hypot(*centre) >= 25 and z["radius_m"] == 12
        assert math.dist(here, centre) >= 45 + 3 * mission["cruise_speed_mps"]
        assert path_home(here, f.route[1:-1], i, zones + [z])
        n += 1


def test_braking_limit_keeps_the_margin_of_k3():
    from aeroforge.verification.uav_verifier_v3 import braking_limit

    for speed, limit in [(0, 4), (3, 4), (5, 4 + 16 / 12), (10, 4 + 91 / 12)]:
        assert math.isclose(braking_limit(4.0, speed), limit)
