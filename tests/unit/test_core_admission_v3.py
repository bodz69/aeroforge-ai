import pytest

from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.application.uav_admission import AdmissionRejected

MISSION = dict(
    takeoff_alt_m=10,
    cruise_speed_mps=3,
    home_tolerance_m=1,
    waypoints=[dict(north_m=75, east_m=0), dict(north_m=75, east_m=75)],
)


def test_clearance_closed_route_and_pins():
    data = proposal("test", MISSION, zones=[dict(north_m=-4, east_m=0, radius_m=2)])
    assert admit(data).max_duration_s == 600
    for n, e in [(0, 0), (30, 0), (35, 35), (75, 15), (-3.99, 0)]:
        with pytest.raises(AdmissionRejected):
            admit(dict(data, zones=[dict(north_m=n, east_m=e, radius_m=2)]))
    for k in ["policy_ref", "verifier_ref"]:
        with pytest.raises(AdmissionRejected):
            admit(dict(data, **{k: dict(data[k], sha256="0" * 64)}))


def test_v3_bounds():
    data = proposal("test", MISSION)
    for change in [
        dict(start=29),
        dict(start=101),
        dict(start=True),
        dict(incident=dict(kind="GPS_LOSS", seed=1.0)),
        dict(incident=dict(kind="BAD", seed=0)),
        dict(zones=[dict(north_m=200, east_m=0, radius_m=1)] * 9),
    ]:
        with pytest.raises(AdmissionRejected):
            admit(data | change)
    est = admit(data).estimate
    minimum = 25 + 100 * est.wh / est.capacity_wh
    assert admit(dict(data, start=minimum + 0.01))
    with pytest.raises(AdmissionRejected):
        admit(dict(data, start=minimum - 0.01))
