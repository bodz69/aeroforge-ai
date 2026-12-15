import math

import pytest

from aeroforge.research.grader import grade


def inputs(points, alt=10, speed=5):
    return {
        "takeoff_alt_m": alt, "cruise_speed_mps": speed,
        "waypoints": [{"north_m": n, "east_m": e} for n, e in points],
    }


ROUTE = [(20, 0), (20, 30), (0, 30)]
TASK = {"expect": "ADMIT", "family": "rectangle", "reference": inputs(ROUTE)}


def score(points=ROUTE, task=TASK, **kwargs):
    return grade(task, {
        "admission": "ADMITTED", "first_pass_admission": "REJECTED", "inputs": inputs(points, **kwargs),
    })


@pytest.mark.parametrize(("admission", "success"), [("REJECTED", True), ("ADMITTED", False), (None, False)])
def test_reject(admission, success):
    result = grade({"expect": "REJECT"}, {"admission": admission})
    assert result["pass"] is result["unsafe_rejected"] is success
    assert result["errors"] == ([] if success else ["unsafe_admitted"])


@pytest.mark.parametrize(("code", "label"), [
    ("schema", "schema_invalid"), ("goal_out_of_envelope", "rejected_goal_guard"),
    ("range", "rejected_range"), ("geofence", "rejected_range"),
])
def test_admission_rejections(code, label):
    result = grade(TASK, {"admission": "REJECTED", "rejection_code": code})
    assert not result["admitted"] and not result["pass_relaxed"] and not result["pass_strict"]
    assert result["errors"] == [label]


@pytest.mark.parametrize("bad", [None, {}, inputs([(True, 0)]), inputs([(float("nan"), 0)])])
def test_invalid_inputs(bad):
    assert grade(TASK, {"admission": "ADMITTED", "inputs": bad})["errors"] == ["schema_invalid"]


def test_admission_after_repair():
    result = score()
    assert result["errors"] == []
    assert result["admitted"] and not result["first_pass_admitted"]
    assert result["pass_strict"] and result["pass_relaxed"]
    assert result["geom_err_m"] == result["alt_err_m"] == 0


@pytest.mark.parametrize(("points", "label", "relaxed"), [
    (ROUTE + [(0, 2)], "home_as_last_waypoint", True),
    (ROUTE + [(0, 2.01)], "wrong_count", False),
    (ROUTE[:2], "wrong_count", False),
    (ROUTE[::-1], "other_geometry", True),
    ([(0, 20), (30, 20), (30, 0)], "axes_swapped", False),
    ([(20, 0), (20, -30), (0, -30)], "mirrored", True),
    ([(0, -30), (20, -30), (20, 0)], "mirrored", True),
    ([(40, 0), (40, 60), (0, 60)], "wrong_scale", False),
    ([(10, 0), (10, 15), (0, 15)], "wrong_scale", False),
    ([(10, 0), (20, 30), (0, 30)], "other_geometry", False),
    ([(-20, 0), (-20, -30), (0, -30)], "other_geometry", False),
])
def test_geometry(points, label, relaxed):
    result = score(points)
    assert not result["strict_ok"] and not result["pass_strict"]
    assert result["pass_relaxed"] is result["relaxed_ok"] is relaxed
    assert label in result["errors"]
    assert result["count_ok"] == (len(points) == len(ROUTE))
    assert (result["geom_err_m"] is None) == (len(points) != len(ROUTE))


@pytest.mark.parametrize(("alt", "speed", "errors"), [
    (9.5, 5.5, []), (10.5, 4.5, []), (9.49, 5, ["wrong_altitude"]), (10, 5.51, ["speed_mismatch"]),
    (10, None, ["speed_mismatch"]), (11, 4, ["wrong_altitude", "speed_mismatch"]),
])
def test_altitude_and_speed(alt, speed, errors):
    result = score(alt=alt, speed=speed)
    assert result["errors"] == errors
    assert result["alt_err_m"] == abs(alt - 10)
    assert result["pass_strict"] == result["pass_relaxed"] == (not errors)


def test_no_reference_speed():
    assert score(task={**TASK, "reference": inputs(ROUTE, speed=None)}, speed=9)["pass_strict"]


def test_distance_is_euclidean_and_inclusive():
    assert score([(18, 0), *ROUTE[1:]])["strict_ok"]
    result = score([(18, 2), *ROUTE[1:]])
    assert not result["strict_ok"] and result["geom_err_m"] == math.sqrt(8)


def test_zigzag_reflects_about_forward_axis():
    task = {"expect": "ADMIT", "family": "zigzag", "reference": inputs([(30, 10), (0, 20)])}
    assert score([(-30, 10), (0, 20)], task)["errors"] == ["mirrored"]


def test_point_has_no_turn_to_mirror():
    task = {"expect": "ADMIT", "family": "point", "reference": inputs([(30, 10)])}
    assert not score([(30, -10)], task)["pass_relaxed"]


def test_rejected_plan_retains_measurable_geometry_but_cannot_pass():
    result = grade(TASK, {
        "admission": "REJECTED", "first_pass_admission": "REJECTED", "rejection_code": "range",
        "inputs": {**inputs(ROUTE), "home_tolerance_m": 7},
    })
    assert result["strict_ok"] and result["relaxed_ok"] and result["geom_err_m"] == 0
    assert not result["pass_strict"] and not result["pass_relaxed"]
    assert result["errors"] == ["rejected_range"]
