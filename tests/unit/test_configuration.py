import json
from aeroforge.skills import configuration as c, registry


def test_configuration():
    for name in ("param_audit", "param_setup"):
        skill = registry.get(name)
        role = registry.role_for(name)
        assert role.model_budget.max_output_tokens == 8192
        if name != "prearm":
            for r in c.RULES:
                assert r["id"] in role.instruction
        for row in skill.generate("dev", 23):
            ref = row["reference"]
            a = ref.get("solution", ref)
            assert skill.grade(row, a, None)["pass_strict"]
            assert not skill.grade(row, {}, None)["pass_strict"]
            assert json.dumps(ref)
