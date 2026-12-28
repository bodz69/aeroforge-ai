"""Exercise the actual sim6 fail-safe paths without a model or mission worker."""

from aeroforge.application import core_trial
from aeroforge.core.params import default_params


def test_fence_can_land_at_home_without_finishing_takeoff():
    spec = core_trial.spec_for("quad_x_2kg")
    changes = {"GF_CEILING_M": 2, "FS_FENCE_ACTION": "LAND", "FS_FENCE_DELAY_S": 0}
    result = core_trial._flight(spec, default_params() | changes, False)
    assert "ACTION_LAND" in {m["id"] for m in result["messages"]}
    assert result["landed_at_home"] and result["landing_error_m"] is not None
    assert not result["passed"]


def test_radio_loss_is_reproducible_on_both_flights():
    result = core_trial.compare(core_trial.content("hexa_x_8kg", {}, True))
    assert result["default"] == result["trial"]
    assert result["passed"]
    codes = {m["id"] for m in result["trial"]["messages"]}
    assert {"FS_LINK", "ACTION_RTL", "MODE_DISARMED"} <= codes
