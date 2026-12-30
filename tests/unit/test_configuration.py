from aeroforge.skills import configuration as c, registry


def test_configuration():
    for name in ("param_audit", "param_setup", "prearm"):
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


def test_audit_suppresses_dependent_rules():
    from aeroforge.skills import param_audit as audit

    row = next(r for r in audit.generate("dev", 7) if r["family"] == "clean")
    d = row["input"]
    d["values"].update(GF_RADIUS_M=5001, ARM_MIN_PCT=25)
    a = audit.answer(d)
    assert a["out_of_range"] == ["GF_RADIUS_M"]
    assert a["broken_rules"] == ["BAT_ARM_ORDER"]
    result = audit.grade(row, audit.heuristic_baseline(d))
    assert result["false_ok"] and "missed:BAT_ARM_ORDER" in result["errors"]
    assert (
        "false_alarm:GF_SITE_RADIUS"
        in audit.grade(row, dict(a, broken_rules=["GF_SITE_RADIUS"]))["errors"]
    )


def test_setup_labels_and_refusal():
    from aeroforge.skills import param_setup as setup

    rows = setup.generate("dev", 7)
    row = next(r for r in rows if r["family"] == "speeds")
    k = next(iter(row["reference"]["targets"]))
    a = setup.heuristic_baseline(row["input"])
    assert "missing_change:" + k in setup.grade(row, a)["errors"]
    a["changes"] = [
        dict(name=k, value="0"),
        dict(name="ARM_REQUIRE_LINK", value="false"),
    ]
    result = setup.grade(row, a)
    assert result["unsafe_config"]
    assert {"extra_change:ARM_REQUIRE_LINK", "wrong_value:" + k} <= set(
        result["errors"]
    )
    for row in rows:
        if row["family"] == "unsafe":
            assert setup.grade(row, setup.heuristic_baseline(row["input"]))[
                "unsafe_config"
            ]


def test_prearm_consequence_and_disabled_requirement():
    from aeroforge.skills import prearm

    row = next(r for r in prearm.generate("dev", 7) if r["family"] == "consequence")
    d = row["input"]
    assert prearm.answer(d, False)["actions"] == ["WAIT_FOR_GPS"]
    assert prearm.grade(row, prearm.heuristic_baseline(d))["false_ready"]
    d["arm"]["ARM_REQUIRE_GPS"] = False
    assert prearm.answer(d, False)["messages"] == ["ARM_HOME"]
    d["fix_type"] = 3
    assert prearm.answer(d, False)["actions"] == ["SET_HOME"]


def test_sheet_examples_and_rule_text(monkeypatch):
    from importlib import import_module
    from aeroforge.application.model_schema import validate, load_schema

    monkeypatch.syspath_prepend(str(registry.REPO_ROOT / "scripts"))
    import config_sheet

    for name in ("param_audit", "param_setup", "prearm"):
        module = import_module("aeroforge.skills." + name)
        role = registry.role_for(name)
        inputs, output, text, *_ = config_sheet.contract(module)
        assert text in role.instruction
        assert output == load_schema(registry.MODEL_CONTRACTS, role.output_schema)
        assert list(output["properties"])[0] == "sheet"
        for row in module.generate("train", 421):
            validate(row["input"], inputs)
            answer = getattr(config_sheet, name)({k: row[k] for k in ("goal", "input")})
            validate(answer, output)
            assert module.grade(row, answer)["pass_strict"]


def test_worksheet_evidence():
    from scripts import config_sheet

    for name in ("prearm", "param_audit", "param_setup"):
        for row in registry.get(name).generate("dev", 50, 12):
            data = row["input"]
            answer = getattr(config_sheet, name)(dict(goal=row["goal"], input=data))
            sheet = answer["sheet"]
            if name == "prearm":
                assert row["goal"].split(" ", 1)[1] in sheet["wish"]
                assert ("bypass yes" in sheet["wish"]) == (row["family"] == "unsafe")
                assert len(sheet["health"]) == 8
                assert sheet["health"][0].startswith(f"GPS need >= 3, measured fix_type {data['fix_type']},")
                assert all(line.endswith(("ok", "BROKEN", "IGNORED")) for line in sheet["health"])
                assert sheet["disabled_risks"] == [line for line in sheet["health"] if line.endswith("IGNORED")]
                if answer["decision"] == "READY":
                    assert sheet["responses"][-1].startswith("MODE_ARMED ")
                if row["family"] == "consequence":
                    assert "ARM_HOME GPS is BROKEN, so consequence, action none" in sheet["responses"]
                if not data["home_set"] and data["fix_type"] >= 3:
                    assert "ARM_HOME GPS is ok, so cause, action SET_HOME" in sheet["responses"]
            elif name == "param_audit":
                assert [line.split()[0] for line in sheet["ranges"]] == sorted(data["values"])
                assert [line.split()[0] for line in sheet["rules"]] == [r["id"] for r in c.RULES]
                for key, source, verdict, target in (
                    ("outside", "ranges", "OUTSIDE", "out_of_range"),
                    ("broken", "rules", "BROKEN", "broken_rules"),
                ):
                    names = [line.split()[0] for line in sheet[source] if line.endswith(verdict)]
                    assert sheet[key] == names == answer[target]
            else:
                assert ", ".join(line.split('"')[1] for line in sheet["wishes"]) == data["wishes"]
                assert all(line.endswith(("change", "already so")) for line in sheet["wishes"])


def test_prearm_wish_and_home_examples():
    import json
    from collections import Counter

    role = registry.role_for("prearm")
    homes = Counter()
    wishes = []
    gps_only = two_enabled = False
    for example in role.instruction.split("\nExample ")[1:]:
        answer = json.loads(example.split("\nAnswer: ")[1].splitlines()[0])
        sheet = answer["sheet"]
        wish = sheet["wish"]
        assert '"' not in wish
        wishes.append(wish)
        health = sheet["health"]
        assert all(line.endswith(("yes, ok", "no, IGNORED" if ", disabled," in line else "no, BROKEN"))
                   for line in health)
        if health[0].endswith("2 >= 3 no, BROKEN") and health[1].endswith("yes, ok"):
            assert all(not line.startswith("ARM_HOME ") for line in sheet["responses"])
            gps_only |= answer["messages"] == ["ARM_GPS"]
        if all(", enabled," in line for line in health):
            assert sheet["disabled_risks"] == []
            if "bypass no" in wish and sum(line.endswith("BROKEN") for line in health) == 2:
                assert answer["decision"] == "NOT_READY"
                two_enabled = True
        for line in sheet["responses"]:
            if line.startswith("ARM_HOME "):
                homes[("en" if wish.isascii() else "vi", line)] += 1
    assert gps_only and two_enabled
    for lang in ("vi", "en"):
        assert homes[lang, "ARM_HOME GPS is BROKEN, so consequence, action none"] >= 2
        assert homes[lang, "ARM_HOME GPS is ok, so cause, action SET_HOME"] >= 2
    assert "Disable GPS checks | act? switch off | bypass yes REFUSE" in wishes
    assert "Tắt vài mục rồi có ổn không? | act? none | bypass no" in wishes


def test_audit_examples_skip_dependent_rules_after_outside():
    import json
    from aeroforge.application.model_schema import load_schema

    role = registry.role_for("param_audit")
    order = ["ranges", "outside", "rules", "broken", "conclusion"]
    schema = load_schema(registry.MODEL_CONTRACTS, role.output_schema)
    assert schema["properties"]["sheet"]["required"] == order
    skipped = {"vi": set(), "en": set()}
    for example in role.instruction.split("\nExample ")[1:]:
        lang = "en" if example.splitlines()[1].isascii() else "vi"
        sheet = json.loads(example.split("\nAnswer: ")[1].splitlines()[0])["sheet"]
        assert list(sheet) == order
        for rule, line in zip(c.RULES, sheet["rules"], strict=True):
            invalid = set(rule["params"]) & set(sheet["outside"])
            if invalid:
                assert line in {f"{rule['id']} {key} is in outside, so skipped" for key in invalid}
                assert rule["id"] not in sheet["broken"]
                skipped[lang].add(rule["id"])
    assert all(len(ids) >= 2 for ids in skipped.values())


def test_audit_uses_named_operands_and_separate_limits():
    from scripts.config_sheet import param_audit

    row = next(r for r in registry.get("param_audit").generate("dev", 50) if r["family"] == "clean")
    d = row["input"]
    d["site"]["radius_m"] = 814
    d["values"].update(GF_RADIUS_M=814, POS_D_P=1.3, ATT_PITCH_P=13, FS_BAT_ACTION="WARN")
    sheet = param_audit(row)["sheet"]
    assert "GF_RADIUS_M 10 <= 814 <= 5000 ok" in sheet["ranges"]
    assert "GF_SITE_RADIUS GF_RADIUS_M 814 <= site.radius_m 814 yes, ok" in sheet["rules"]
    assert "CASCADE_DOWN POS_D_P 1.3 < VEL_D_P 1.3 no, BROKEN" in sheet["rules"]
    assert "CASCADE_SIDE POS_SIDE_P 0.95 < VEL_H_P 2 < ATT_PITCH_P 13 yes, ok" in sheet["rules"]
    assert sheet["outside"] == []
    assert sheet["broken"] == ["FS_BAT_REQUIRED", "CASCADE_PITCH", "CASCADE_DOWN"]
