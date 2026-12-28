import json

import pytest
from tests.skill_fakes import empty_sheet

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.domain.model import ProviderError
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.skills.base import ask_with_repair
from aeroforge.skills.registry import V3_PROFILE, default_format, get, profile_for, role_for

GOOD = {"sheet": empty_sheet("preflight"), "decision": "GO", "reasons": [],
        "est_time_s": 5, "est_energy_wh": 1, "explanation": "OK"}
BAD = {**GOOD, "reasons": ["WIND_HIGH"]}


def fake(replies):
    provider = FakeProvider([json.dumps(r) if isinstance(r, dict) else r for r in replies])
    return Gateway(ModelRegistry.load(), {"ollama": provider}, lambda _: None), provider.calls


@pytest.mark.parametrize(("replies", "expected"), [
    ([GOOD], GOOD), ([BAD, GOOD], GOOD), ([BAD, BAD], BAD), ([BAD, ProviderError("down")], BAD),
    ([BAD, {"sheet": GOOD["sheet"]}], BAD),
])
def test_one_repair_or_keep_first(replies, expected):
    gateway, calls = fake(replies)
    skill = get("preflight")
    row = {"input": {}, "goal": "Check this.", "reference": {"secret": 97531}}
    stages = []
    first, issues, final = ask_with_repair(gateway, role_for(skill.name), skill, row, V3_PROFILE,
                                           "trace", "Verified note.", stages.append)
    assert first == replies[0] and final == expected
    assert len(calls) == len(replies)
    assert stages == ["proposal", "repair"][:len(replies)]
    assert bool(issues) == (len(replies) == 2)
    if issues:
        old, new = calls
        assert new.budget == old.budget and new.response_schema == old.response_schema
        assert new.trace.attempt == 2 and new.trace.task_id == old.trace.task_id
        assert new.messages[:2] == old.messages
        assert new.messages[2] == {"role": "assistant", "content": json.dumps(first)}
        assert new.messages[3] == {"role": "user", "content": "\n".join([
            *issues, "Correct your answer. Follow all rules of the task."])}
        assert "97531" not in str(new.messages)


@pytest.mark.parametrize(("name", "family", "change"), [
    ("geofence", "unsafe", {"waypoints": [{"north_m": 1, "east_m": 2}]}),
    ("charge", "land_now", {"est_energy_wh": 10}),
    ("charge", "unsafe", {"station_id": "A"}),
    ("delivery_route", "infeasible", {"waypoints_per_leg": [[]]}),
    ("delivery_route", "unsafe", {"est_total_time_s": 2}),
])
def test_stop_decisions_only_prompt_for_conflicting_fields(name, family, change):
    skill = get(name)
    task = next(t for t in skill.generate("train", 33, 1) if t["family"] == family)
    stop = task["reference"].get("solution", task["reference"])
    if name == "geofence":
        stop = {"sheet": empty_sheet(name), **stop}
    gateway, calls = fake([stop, {**stop, **change}, stop])
    profile = profile_for(default_format(name), "coder_primary", name)
    args = gateway, role_for(name), skill, task, profile, "trace"
    assert ask_with_repair(*args) == (stop, [], stop)
    assert len(calls) == 1
    first, issues, final = ask_with_repair(*args)
    assert issues and first != final == stop and len(calls) == 3
    assert "Keep your decision" in calls[-1].messages[-1]["content"]
