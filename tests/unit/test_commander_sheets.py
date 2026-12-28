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
    assert load_named_role("uav_reroute").instruction.startswith("You guide")
    covered = set()
    for message, answer in roles.reroutes(json.loads(
        Path(roles.__file__).with_name("reroute_examples.json").read_bytes()
    )["examples"]):
        request = dict(json.loads(message), battery_pct=100, alt_m=10, cruise_speed_mps=6)
        assert not rules.reroute_violations(answer, dict(input=request))
        sheet = answer["sheet"]
        assert list(sheet) == ["kept", "legs", "zones", "blocked", "bends", "decision", "route"]
        if answer["command"] == "RTL":
            covered.add("RTL")
        elif any(line.endswith("DROP") for line in sheet["kept"]):
            covered.add("drop")
        if not sheet["blocked"]:
            assert not sheet["bends"]
        else:
            assert sheet["bends"][0] == sheet["blocked"][0]
            for line in sheet["blocked"]:
                name, data = line.split(": ")
                leg, zone = name.split(" by ")
                covered.add("first" if leg.startswith("UAV") else "last" if leg.endswith("home") else "middle")
                prefix = f"{leg}, {zone}: " + data.split(", along")[0]
                assert any(z.startswith(prefix) and z.endswith("negative: BLOCKING") for z in sheet["zones"])
    assert covered == {"first", "middle", "last", "drop", "RTL"}


def test_blocked_legs_keep_their_own_geometry():
    request = dict(north_m=0, east_m=0, waypoints=[dict(north_m=100, east_m=0)],
                   zones=[dict(north_m=40, east_m=0, radius_m=12)])
    sheet, answer = work_sheets.reroute(request)
    assert sheet["blocked"] == [
        "UAV to waypoint 1 by zone 1: from N=0 E=0 to N=100 E=0, leg N 100, E 0, d 100, along 4000, side 0",
        "waypoint 1 to home by zone 1: from N=100 E=0 to N=0 E=0, leg N -100, E 0, d 100, along 6000, side 0",
    ]
    assert [line for line in sheet["bends"] if " by zone " in line] == sheet["blocked"]
    assert len(answer["waypoints"]) == 3 and answer["waypoints"][1] == request["waypoints"][0]
    assert "D - along 10000 - 4000 = 6000, positive" in sheet["zones"][0]
    assert "room 0 - 14 = -14, negative: BLOCKING" in sheet["zones"][0]


def test_zero_room_is_clear():
    request = dict(goal="Visit the point 50 m east of home and return.",
                   zones=[dict(north_m=0, east_m=59, radius_m=9)])
    answer = work_sheets.commander(request)
    assert answer["kind"] == "VISIT"
    assert "target outside circle: room 9 - 9 = 0, not negative: OK" in answer["sheet"]["limits"]
    sample = roles.sample("NOMINAL")
    sample["vehicle_log.csv"] = sample["vehicle_log.csv"].replace("12,3,0.5", "6,10,1.5")
    answer = work_sheets.flight_review(sample)
    assert answer["label"] == "NOMINAL"
    for field in ("sats", "link_age_s", "gps_error_m"):
        assert "at second 2" in answer["sheet"][field][0]
        assert "= 0, not negative: OK" in answer["sheet"][field][0]
