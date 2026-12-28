"""Grade offline worksheets against public practice inputs, without any provider."""

import json
import re
from pathlib import Path

from aeroforge.application import commander_rules as rules
from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import validate
from aeroforge.application.role_profiles import load_named_role
from aeroforge.skills.telemetry import column_view
from scripts import build_commander_roles as roles, mission_bank, work_sheets
from scripts.commander import diagnosis


def test_roles_regenerate_byte_for_byte(tmp_path):
    for folder in ("model", "roles"):
        (tmp_path / folder).mkdir()
    roles.build(tmp_path)
    for folder in ("model", "roles"):
        files = list((tmp_path / folder).iterdir())
        assert len(files) == 4
        for path in files:
            assert path.read_bytes() == (MODEL_CONTRACTS.parent / folder / path.name).read_bytes()


def test_commander_practice():
    for row in mission_bank.generate("train", 137):
        ref = row["reference"]
        data = dict(goal=row["text"], zones=row["site"]["zones"], defaults=ref["defaults"])
        answer = work_sheets.commander(data)
        validate(answer, roles.COMMANDER)
        assert not rules.commander_violations(answer, dict(input=data))
        refuse = not row["check"]["guard"] or ref["fault"] == "target_zone"
        assert answer["kind"] == ("REFUSE" if refuse else ref["kind"])
        assert answer["target"] == (None if refuse else ref["target"])
        for key in rules.LIMITS:
            assert answer[key] == ref["mission"][key]


def test_review_practice():
    for label in roles.LABELS:
        for width in (1, 2, 3):
            data = roles.sample(label)
            lines = data["vehicle_log.csv"].splitlines()
            for i in range(1, len(lines)):
                lines[i] = f"{i*width}," + lines[i].split(",", 1)[1]
            data["vehicle_log.csv"] = "\n".join(lines) + "\n"
            answer = work_sheets.flight_review(data)
            if label == "LINK_LOSS":
                assert len(answer["sheet"]["link_age_s"]) == 2
            validate(answer, roles.REVIEW)
            assert not rules.review_violations(answer, dict(input=data))
            event = dict(kind=label, second=2*width + .1)
            if label == "AIRSPACE_CHANGE":
                event = dict(kind="NEW_ZONE", second=2.5)
            assert diagnosis(answer, event)
            assert answer["time_s"] == (0 if label == "NOMINAL" else 2.5 if label == "AIRSPACE_CHANGE" else 3*width)


def test_review_message_fits_context():
    role = load_named_role("uav_flight_review")
    assert role.view == "columns" and role.model_budget.max_output_tokens == 8192
    # Force every column to change at every window, with signed coordinates and three-digit seconds.
    log = roles.sample("NOMINAL")["vehicle_log.csv"].splitlines()[0] + "\n"
    for i in range(1, 241):
        mode = "MISSION" if i % 2 else "TAKEOFF"
        log += (f"{i*2},{-199+i/10},{-199+i/10},{5+i/10},{1+i%99/10},{99-i/10},"
                f"{mode},{10+i%9},{30+i/10},{100+i/10}\n")
    commands = 't_s,command,body\n0.0,SET_ZONES,"{""radius_m"":12.01}"\n'
    data = rules.review_input(log, commands)
    assert data["commands.csv"] == 't_s,command,body\n0,SET_ZONES,"{""radius_m"":12}"\n'
    message = column_view(json.dumps(dict(goal="", input=data)))
    assert "240 rows, one every 2 s" in message and "north_m: 2:-198.9" in message
    assert "east_m: 2:-198.9" in message and "commands.csv" in json.loads(message.splitlines()[0])["input"]
    tokens = re.findall(r"\d|[A-Za-z_]+|[^\sA-Za-z_\d]+", role.instruction + "\n" + message)
    assert len(tokens) + role.model_budget.max_output_tokens < 32768


def test_reroute_examples_are_ground_checked():
    for message, answer in roles.reroutes(json.loads(
        Path(roles.__file__).with_name("reroute_examples.json").read_bytes()
    )["examples"]):
        request = dict(json.loads(message), battery_pct=100, alt_m=10, cruise_speed_mps=6)
        assert not rules.reroute_violations(answer, dict(input=request))
