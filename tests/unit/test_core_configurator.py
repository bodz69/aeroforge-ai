import pytest

from aeroforge.application import core_params, core_trial
from aeroforge.core import params


def test_registry_is_complete_and_independent():
    groups = core_params.registry()
    entries = [p for group in groups for p in group["params"]]
    assert len(groups) == 9
    assert len(entries) == len(params.default_params())
    assert {p["name"]: p["default"] for p in entries} == params.default_params()
    for entry in entries:
        original = params.meta(entry["name"])
        assert entry["choices"] == original.get("values", [])
        for key in ("type", "desc_vi", "desc_en", "min", "max", "unit"):
            assert entry[key] == original[key]
    entries[0]["default"] = None
    assert core_params.registry()[0]["params"][0]["default"] is not None


@pytest.mark.parametrize("changes,code", [
    ({"BAT_LOW_PCT": 30}, "BAT_ARM_ORDER"),
    ({"GF_ENABLE": 1}, "wrong_type"),
    ({"ARM_MIN_SATS": False}, "wrong_type"),
    ({"NAV_CLIMB_MPS": 6}, "NAV_CLIMB_LIMIT"),
    ({"GF_RADIUS_M": 301}, "GF_SITE_RADIUS"),
    ({"Unknown": []}, "unknown_param"),
])
def test_review(changes, code):
    spec = core_trial.spec_for("quad_x_2kg")
    assert core_params.review({}, spec, core_trial.SITE) == {"errors": [], "warnings": []}
    issues = core_params.review(changes, spec, core_trial.SITE)
    issue, = issues["errors"]
    expected, = params.check(changes, spec, core_trial.SITE)
    assert issue["id"] == code
    assert issue["msg_vi"] == expected.msg_vi
    assert issue["params"] == expected.params


def test_trial_identity():
    inputs = core_trial.content("quad_x_2kg", {"BAT_LOW_PCT": 15, "ARM_MIN_SATS": 8}, False)
    original = core_trial.fingerprint(inputs)
    assert original == core_trial.fingerprint(dict(reversed(inputs.items())))
    for change in (dict(vehicle="hexa_x_8kg"), dict(overrides={"BAT_LOW_PCT": 15}), dict(link_loss=True),
                   dict(release_id="other"), dict(site={})):
        assert original != core_trial.fingerprint(inputs | change)
    with pytest.raises(ValueError):
        core_trial.compare(inputs | {"release_id": "other"})
