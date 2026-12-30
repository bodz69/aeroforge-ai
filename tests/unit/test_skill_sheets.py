"""The methods in the texts of answer format v3 lead to the reference when they are followed without a slip."""

from types import SimpleNamespace

import pytest

from aeroforge.application.model_schema import validate
from aeroforge.application.uav_planning import plan_mission
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.skills import registry
from scripts import roles_v3
from scripts.skill_sheets import SHEETS, check


@pytest.mark.parametrize("name", SHEETS)
def test_following_the_sheet_gives_the_reference(name):
    right, total, wrong = check(name, 1)
    assert total >= 160 and right == total, wrong


def test_committed_roles_are_what_the_script_builds(tmp_path):
    for name in roles_v3.FIELDS:
        roles_v3.build(name, contracts=tmp_path, roles=tmp_path)
    for name in registry.SHEET_SKILLS:
        contracts = registry.MODEL_CONTRACTS if name == "pid_tune" else tmp_path
        roles_v3.with_schema(name, contracts=contracts, roles=tmp_path)
    built = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    assert len(built) == 2 * len(roles_v3.FIELDS) + len(registry.SHEET_SKILLS) + 4
    for name, data in built.items():
        folder = registry.MODEL_CONTRACTS if name.endswith(".v3.json") else registry.ROLES_V3_DIR
        assert (folder / name).read_bytes() == data, name


def test_examples_follow_their_contracts():
    for name, specs in roles_v3.EXAMPLES.items():
        schema = roles_v3.contract(name)[1]
        for spec in specs:
            _, answer = roles_v3.example(name, spec)
            validate(answer, schema)
            assert list(answer["sheet"]) == list(roles_v3.FIELDS[name])


def test_plan_goals_reach_the_model_with_their_own_letters():
    sent = []

    def call(request, **_):
        sent.append(request.messages[1]["content"])
        raise InvalidStructuredOutput("enough")

    for fmt in ("v1", "v3"):
        plan_mission(SimpleNamespace(call=call), registry.role_for("plan", answer_format=fmt), "Bay 20 m hướng bắc.", "p", "t")
    assert "\\u01b0" in sent[0] and sent[1] == '{"goal": "Bay 20 m hướng bắc."}'
