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
    # Even with matching lists, the stated bounds hold and the rule should be skipped.
    sheet["ranges"] = [s.replace(" ok", " OUTSIDE") if s.startswith("POS_D_P ") else s for s in sheet["ranges"]]
    sheet["rules"][-1] = sheet["rules"][-1].replace("yes, ok", "no, BROKEN")
    answer.update(out_of_range=sheet["outside"], broken_rules=sheet["broken"])
    issues = check(answer, data)
    assert any("line for POS_D_P" in msg and "which holds" in msg for msg in issues)
    assert "POS_D_P is in outside, but the rule CASCADE_DOWN compares it." in issues
    sheet["ranges"][0] = "ARM_MIN_PCT 0 <= 12 <= 100 ok"
    sheet["rules"][-1] = "CASCADE_DOWN POS_D_P 7 < VEL_D_P 1.3 no, BROKEN"
    messages = " ".join(check(answer, data))
    assert "ARM_MIN_PCT" in messages and "CASCADE_DOWN" in messages and "POS_D_P" in messages


def test_audit_uses_only_the_stated_bounds():
    data, answer = example("param_audit", "clean")
    data["input"]["values"]["FS_HOLD_S"] = 82
    sheet = answer["sheet"]
    sheet["ranges"] = ["FS_HOLD_S 0 <= 82 <= 120 OUTSIDE"]
    sheet["outside"] = answer["out_of_range"] = ["FS_HOLD_S"]
    sheet["conclusion"] = "1 outside, 0 broken, so FIX_REQUIRED"
    answer["verdict"] = "FIX_REQUIRED"
    check = get("param_audit").violations
    assert check(answer, data) == ["The line for FS_HOLD_S says 0 <= 82 <= 120, which holds, but ends OUTSIDE."]
    sheet["ranges"] = ["FS_HOLD_S 0 <= 82 <= 81 OUTSIDE"]
    assert not check(answer, data)
    assert "FS_HOLD_S 0 <= 82 <= 120 ok" in role_for("param_audit").instruction


@pytest.mark.parametrize(("line", "conflict"), [
    ("R 1.3 < 1.30 yes, ok", True),
    ("R 1.3 <= 1.30 yes, ok", False),
    ("R A 0.95 < B 2 < C 13 no, BROKEN", True),
    ("R A 0.95 < B 2 < C 2 yes, ok", True),
    ("R 3 < 2 <= 4 no, BROKEN", False),
    ("R -2 < 0 <= 0 no, ok", True),
    ("R 2 < 2 no, ok", True),
    ("R 1.00000000000000001 < 1.00000000000000002 yes, ok", False),
    ("R NONE allowed HOLD/RTL/LAND yes, ok", False),
])
def test_audit_stated_comparisons(line, conflict):
    data, answer = example("param_audit", "clean")
    answer["sheet"]["rules"] = [line]
    if line.endswith("BROKEN"):
        answer["sheet"].update(broken=["R"], conclusion="0 outside, 1 broken, so FIX_REQUIRED")
        answer.update(broken_rules=["R"], verdict="FIX_REQUIRED")
    assert bool(get("param_audit").violations(answer, data)) == conflict


def test_excluded_rule_cannot_add_a_failure():
    data, _ = example("param_audit", "clean")
    data["input"]["values"]["GF_CEILING_M"] = 121
    answer = config_sheet.param_audit(data)
    sheet = answer["sheet"]
    check = get("param_audit").violations
    assert not check(answer, data)
    ceiling = data["input"]["site"]["ceiling_m"]
    comparison = f"GF_SITE_CEILING GF_CEILING_M 121 <= site.ceiling_m {ceiling}"
    sheet["rules"] = [comparison + " yes, ok"]
    assert not check(answer, data)  # An older sheet may leave an excluded rule ok.
    sheet["rules"] = [comparison + " no, BROKEN"]
    assert "GF_CEILING_M is in outside, but the rule GF_SITE_CEILING compares it." in check(answer, data)


def test_ignored_examples_and_responses():
    seen = {"en": set(), "vi": set()}
    for block in role_for("prearm").instruction.split("\nExample ")[1:]:
        user, response = block.split("\nAnswer: ")
        data = json.loads(user.split("\nUser: ")[1])
        answer = json.loads(response.splitlines()[0])
        assert not get("prearm").violations(answer, data)
        sheet = answer["sheet"]
        ignored = [line for line in sheet["health"] if line.endswith("IGNORED")]
        assert ignored == sheet["disabled_risks"]
        if ignored:
            broken = ["ARM_" + line.split()[0] for line in sheet["health"] if line.endswith("BROKEN")]
            assert answer["messages"] == (broken or ["MODE_ARMED"])
            lang = "en" if data["goal"].isascii() else "vi"
            seen[lang].add((len(ignored), len(broken)))
    assert seen["vi"] == seen["en"] == {(1, 0), (2, 0), (1, 1)}


def test_ignored_gps_and_legacy_disabled_marks():
    data, _ = example("prearm", "consequence")
    data["input"]["arm"]["ARM_REQUIRE_GPS"] = False
    answer = config_sheet.prearm(data)
    check = get("prearm").violations
    sheet = answer["sheet"]
    assert sheet["responses"] == ["ARM_HOME GPS is IGNORED, so consequence, action WAIT_FOR_GPS"]
    assert sheet["health"][6].endswith("yes, ok")
    assert sheet["disabled_risks"] == [sheet["health"][0]]
    sheet["conclusion"] = "bypass no, 1 ARM_ messages, so NOT_READY"
    assert not check(answer, data)
    sheet["disabled_risks"] = []
    assert any("disabled_risks" in issue for issue in check(answer, data))
    sheet["health"][0] = sheet["health"][0].replace("IGNORED", "BROKEN")
    sheet["responses"][0] = sheet["responses"][0].replace("IGNORED", "BROKEN")
    sheet["disabled_risks"] = ["GPS unchecked", "MIN_SATS unchecked"]
    assert not check(answer, data)
    sheet["health"][0] = sheet["health"][0].replace("disabled", "enabled")
    assert any("ARM_REQUIRE_GPS" in issue for issue in check(answer, data))


def test_schema_rejects_disabled_broken_but_replay_reads_it():
    from aeroforge.application.model_schema import validate
    from aeroforge.domain.model import InvalidStructuredOutput
    from aeroforge.skills import prearm

    data, _ = example("prearm", "ready")
    data["input"]["arm"]["ARM_REQUIRE_MAG"] = False
    data["input"]["compass_calibrated"] = False
    answer = config_sheet.prearm(data)
    _, schema, _ = config_sheet.contract(prearm)
    validate(answer, schema)
    sheet = answer["sheet"]
    sheet["health"][3] = sheet["health"][3].replace("IGNORED", "BROKEN")
    sheet["disabled_risks"] = ["MAG unchecked"]
    with pytest.raises(InvalidStructuredOutput):
        validate(answer, schema)
    assert not prearm.violations(answer, data)
    sheet["responses"] = ["ARM_MAG cause, action CALIBRATE_COMPASS"]
    assert any("MAG" in issue for issue in prearm.violations(answer, data))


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
