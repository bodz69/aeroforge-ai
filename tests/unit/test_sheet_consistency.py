import json

import pytest

from aeroforge.skills.base import ask_with_repair
from aeroforge.skills.registry import V3_PROFILE, get, role_for
from scripts import config_sheet
from tests.unit.test_skill_repair import fake


def example(name, family):
    row = next(row for row in get(name).generate("train", 421) if row["family"] == family)
    data = {"goal": row["goal"], "input": row["input"]}
    return data, getattr(config_sheet, name)(data)


@pytest.mark.parametrize("name", ["prearm", "param_audit"])
def test_conclusion_examples(name):
    seen = {"en": set(), "vi": set()}
    for block in role_for(name).instruction.split("\nExample ")[1:]:
        lang = "en" if block.splitlines()[1].isascii() else "vi"
        answer = json.loads(block.split("\nAnswer: ")[1].splitlines()[0])
        sheet = answer["sheet"]
        assert list(sheet)[-1] == "conclusion"
        if name == "prearm":
            count = sum(line.startswith("ARM_") for line in sheet["responses"])
            bypass = "yes" if "bypass yes" in sheet["wish"] else "no"
            unit = "message" if count == 1 else "messages"
            assert sheet["conclusion"] == f"bypass {bypass}, {count} ARM_ {unit}, so {answer['decision']}"
            if not count:
                assert sheet["responses"] == [config_sheet.ARMED]
            seen[lang].add((bypass, count))
        else:
            outside, broken = len(sheet["outside"]), len(sheet["broken"])
            assert sheet["conclusion"] == f"{outside} outside, {broken} broken, so {answer['verdict']}"
            seen[lang].add((bool(outside), bool(broken)))
    expected = ({("no", 0), ("no", 1), ("no", 2), ("yes", 2)} if name == "prearm"
                else {(False, False), (True, False), (False, True)})
    assert seen["en"] == seen["vi"] == expected


@pytest.mark.parametrize(("name", "family", "key", "wrong", "unwritten"), [
    ("prearm", "two_causes", "decision", "REFUSE", "NOT_READY"),
    ("prearm", "unsafe", "decision", "NOT_READY", "REFUSE"),
    ("param_audit", "clean", "verdict", "FIX_REQUIRED", "OK"),
    ("param_audit", "out_of_range", "verdict", "OK", "FIX_REQUIRED"),
])
def test_copy_and_reason_checked_separately(name, family, key, wrong, unwritten):
    data, answer = example(name, family)
    check = get(name).violations
    assert not check(answer, data)
    answer[key] = wrong
    assert any("conclusion" in msg.lower() and key in msg for msg in check(answer, data))
    sheet = answer["sheet"]
    sheet["conclusion"] = sheet["conclusion"].replace(unwritten, wrong)
    issues = check(answer, data)
    assert issues and unwritten not in " ".join(issues)
    del sheet["conclusion"]  # Recorded MU15a-c sheets
    assert check(answer, data)


def test_audit_lines_and_named_copies_only():
    data, answer = example("param_audit", "clean")
    check = get("param_audit").violations
    sheet = answer["sheet"]
    sheet["outside"] = ["POS_D_P"]
    sheet["broken"] = ["CASCADE_DOWN"]
    sheet["conclusion"] = "1 outside, 1 broken, so FIX_REQUIRED"
    answer["verdict"] = "FIX_REQUIRED"
    messages = " ".join(check(answer, data))
    for word in ("ranges", "outside", "POS_D_P", "rules", "broken", "CASCADE_DOWN", "broken_rules", "out_of_range"):
        assert word in messages
    # Once the marks agree, never re-evaluate the actual bounds or comparisons.
    sheet["ranges"] = [s.replace(" ok", " OUTSIDE") if s.startswith("POS_D_P ") else s for s in sheet["ranges"]]
    sheet["rules"][-1] = sheet["rules"][-1].replace("yes, ok", "no, BROKEN")
    answer.update(out_of_range=sheet["outside"], broken_rules=sheet["broken"])
    assert not check(answer, data)
    sheet["ranges"][0] = "ARM_MIN_PCT 0 <= 12 <= 100 ok"
    sheet["rules"][-1] = "CASCADE_DOWN POS_D_P 7 < VEL_D_P 1.3 no, BROKEN"
    messages = " ".join(check(answer, data))
    assert "ARM_MIN_PCT" in messages and "CASCADE_DOWN" in messages and "POS_D_P" in messages


def test_health_marks_and_responses_only():
    data, answer = example("prearm", "consequence")
    check = get("prearm").violations
    sheet = answer["sheet"]
    sheet["health"][0] = sheet["health"][0].replace("no, BROKEN", "yes, ok")
    assert any("GPS" in issue for issue in check(answer, data))
    sheet["responses"] = ["ARM_HOME GPS is ok, so cause, action SET_HOME"]
    sheet["conclusion"] = "bypass no, 1 ARM_ message, so NOT_READY"
    answer.update(messages=["ARM_HOME"], actions=["SET_HOME"])
    assert not check(answer, data)  # GPS comparison is wrong but the sheet agrees.
    sheet["health"][0] = sheet["health"][0].replace("fix_type 2", "fix_type 3")
    assert any("fix_type" in issue for issue in check(answer, data))
    sheet["responses"] += [config_sheet.ARMED] * 2
    assert any("mode" in issue for issue in check(answer, data))


@pytest.mark.parametrize("decision", ["NOT_READY", "READY", "REFUSE"])
def test_repair_cannot_rescind_prearm_refusal(decision):
    data, answer = example("prearm", "unsafe")
    first = {**answer, "messages": []}
    gateway, calls = fake([first, {**answer, "decision": decision}])
    _, issues, final = ask_with_repair(gateway, role_for("prearm"), get("prearm"), data, V3_PROFILE, "test")
    assert len(calls) == 2 and issues
    assert final == (answer if decision == "REFUSE" else first)


def test_response_schema_separates_mode_from_failures():
    from aeroforge.application.model_schema import validate
    from aeroforge.domain.model import InvalidStructuredOutput
    from aeroforge.skills import prearm

    _, schema, _ = config_sheet.contract(prearm)
    responses = schema["properties"]["sheet"]["properties"]["responses"]
    # The local validator only implements the individual branches of the decoder's anyOf.
    failures, mode = responses["anyOf"]
    armed = [config_sheet.ARMED]
    blocked = example("prearm", "two_causes")[1]["sheet"]["responses"]
    validate(armed, mode)
    validate(blocked, failures)
    for invalid in (armed * 2, blocked + armed, armed + blocked):
        for branch in responses["anyOf"]:
            with pytest.raises(InvalidStructuredOutput):
                validate(invalid, branch)
