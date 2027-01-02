"""Grade offline worksheets against public practice inputs, without any provider."""

import json
import re
from pathlib import Path

from aeroforge.application import commander_rules as rules
from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import validate
from aeroforge.application.role_profiles import load_named_role
from aeroforge.skills.registry import role_for
from aeroforge.skills.telemetry import column_view
from scripts import build_commander_roles as roles, mission_bank, work_sheets
from scripts.commander import diagnosis


def test_roles_regenerate_byte_for_byte(tmp_path):
    for folder in ("model", "roles"):
        (tmp_path / folder).mkdir()
    roles.build(tmp_path)
    for folder in ("model", "roles"):
        files = list((tmp_path / folder).iterdir())
        assert len(files) == (4 if folder == "model" else 5)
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
            validate(answer, roles.REVIEW)
            data["windows"] = rules.review_windows(data["vehicle_log.csv"])
            assert not rules.review_violations(answer, dict(input=data))
            sheet = answer["sheet"]
            for field in ("gps_error_m", "battery_pct"):
                assert [line.split()[0] for line in sheet[field]] == data["windows"].split(", ")
            assert sheet["commands"][1] == "0 SET_ZONES: at 0, known zones, ok"
            assert len(sheet["commands"]) == len(data["commands.csv"].splitlines()) - 1
            onset = {"NOMINAL": 0, "GPS_LOSS": 14, "GPS_GLITCH": 37, "LINK_LOSS": 24, "BATTERY_DROP": 8}
            second = 46.3 if label == "AIRSPACE_CHANGE" else onset[label] * width
            assert diagnosis(answer, dict(kind="NEW_ZONE" if label == "AIRSPACE_CHANGE" else label, second=second))
            assert answer["time_s"] == second
            assert sheet["broken"] == ([] if not second else [f"{label} from second {second}"])


def test_tail_is_inspected_without_an_extra_window():
    data = roles.sample("NOMINAL")
    data["vehicle_log.csv"] = data["vehicle_log.csv"].rstrip().rsplit(",", 1)[0] + ",1.6\n"
    answer = work_sheets.flight_review(data)
    assert answer["time_s"] == 53.1 and answer["label"] == "LINK_LOSS"
    assert answer["sheet"]["link_age_s"] == ["1-53:0.5 limit 1.5: ok", "53.1:1.6 limit 1.5: BROKEN"]
    # Rows of equal numbers written from habit are caught by comparing them with the log. The repair names no value.
    data["windows"] = rules.review_windows(data["vehicle_log.csv"])
    answer["sheet"]["link_age_s"] = ["1-53.1:0.5 limit 1.5: ok"]
    issues = rules.review_violations(answer, dict(input=data))
    assert issues == ["link_age_s must have one line for each of its 2 entries, copied from vehicle_log in order. Line 1 differs."]
    # A single earlier breach in another column wins even though that column comes later.
    data["vehicle_log.csv"] = re.sub(r"(?m)^(19,.*?,12,)[^,]+,", r"\g<1>10.1,", data["vehicle_log.csv"])
    answer = work_sheets.flight_review(data)
    assert answer["label"] == "GPS_GLITCH" and answer["time_s"] == 19
    assert len(answer["sheet"]["broken"]) == 2


def test_review_message_fits_context():
    role = load_named_role("uav_flight_review")
    assert role.output_schema == "UavFlightReview.v2"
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


def test_windows_follow_the_log_and_examples_differ_in_length():
    def log(*times):
        return "t_s,alt_m\n" + "".join(f"{t},1\n" for t in times)
    assert rules.review_windows(log(*range(1, 71))) == "1-10, 11-20, 21-30, 31-40, 41-50, 51-60, 61-70"
    assert rules.review_windows(log(*range(1, 71), 70.1)).endswith("61-70, 70.1")
    assert rules.review_windows(log(*range(1, 71), 70.1), tail=False).endswith("61-70")
    for end in (71, 72):
        table = log(*range(1, end + 1), end + .1)
        assert rules.review_windows(table).endswith(f"61-{end}, {end}.1")
        assert rules.review_windows(table, tail=False).endswith(f"61-70, 71-{end}")
        assert rules.review_windows(log(*range(1, end + 1))).endswith(f"61-{end}")
    assert rules.review_windows(log(1, 2)) == "1-2"
    assert rules.review_windows(log(*range(1, 74))).endswith("61-70, 71-73")
    # Six windows in every example once made the model write six windows for every flight.
    counts = [len(answer["sheet"]["gps_error_m"]) for _, answer in roles.reviews()]
    assert len(set(counts)) == len(counts) and min(counts) <= 3 and max(counts) >= 7


def test_commander_plan_role_pairs_turns_and_adds_rectangles():
    mine, skill = load_named_role("uav_commander_plan"), role_for("plan", answer_format="v3")
    text = skill.instruction.split("\nReply with exactly one JSON object")[0]
    before, after = text.split("\ndirections: ")[0], text.split("\nroute: ", 1)[1]
    assert mine.instruction.startswith(before) and mine.output_schema == skill.output_schema
    table, added = mine.instruction[len(before):].split("\nroute: " + after)
    for facing, left, right in (("north", "west", "east"), ("east", "north", "south"),
                                ("south", "east", "west"), ("west", "south", "north")):
        assert f"left of {facing} is {left} | right of {facing} is {right}" in table
    assert added.count("\nExample ") == 2 and added.count("leg 4: automatic return home") == 2


def test_reroute_examples_are_ground_checked():
    assert load_named_role("uav_reroute").instruction.startswith("You guide")
    covered = set()
    for message, answer in roles.reroutes(json.loads(
        Path(roles.__file__).with_name("reroute_examples.json").read_bytes()
    )["examples"]):
        request = dict(json.loads(message), battery_pct=100, alt_m=10, cruise_speed_mps=6)
        assert [z for z in request["zones"] if z.get("new")] == [request["zones"][-1]]
        assert not rules.reroute_violations(answer, dict(input=request))
        sheet = answer["sheet"]
        assert list(sheet) == ["kept", "legs", "zones", "blocked", "bends", "decision", "route"]
        if answer["command"] == "RTL":
            covered.add("RTL")
        elif any(line.endswith("DROP") for line in sheet["kept"]):
            covered.add("drop")
        if any("below 1: base end" in line for line in sheet["bends"]):
            assert answer["command"] == "REROUTE"
            covered.add("short")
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
    assert covered == {"first", "middle", "last", "drop", "RTL", "short"}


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
    sample["vehicle_log.csv"] = re.sub(r",12,[^,]+,0.5\n", ",6,10,1.5\n", sample["vehicle_log.csv"])
    answer = work_sheets.flight_review(sample)
    assert answer["label"] == "NOMINAL"
    assert answer["sheet"]["broken"] == []
    assert answer["sheet"]["gps_error_m"][0].endswith(" 10, limit 10: ok")
    assert answer["sheet"]["sats"][1] == "2-53:6 limit 6: ok"
    assert answer["sheet"]["link_age_s"][1] == "2-53:1.5 limit 1.5: ok"


def test_false_turns_come_from_the_sheet_alone():
    lines = ["leg 1 west", "leg 2: right of west is south", "leg 3: right of south is west", "leg 4: automatic return home, no waypoint"]
    issues = rules._false_turns({"directions": lines})
    assert issues == ["The sheet says 'right of west is south', which is wrong: right of west is north."]
    turns = {"left": ("west", "north", "east", "south"), "right": ("east", "south", "west", "north")}
    right = [f"leg 2: {side} of {a} is {b}" for side, to in turns.items() for a, b in zip(("north", "east", "south", "west"), to, strict=True)]
    assert rules._false_turns({"directions": right}) == [] == rules._false_turns({})


def test_visit_distance_is_copied():
    def check(line, goal, altitude=6):
        back = "tây 95 m: N=0 E=0 (automatic return)"
        return rules._miscopied_distance(dict(sheet={"directions": [line, back]}, takeoff_alt_m=altitude), goal)

    goal = "Visit the marker 95 m east, altitude 6 m."
    assert "95 m but writes N=0 E=90" in check("đông 95 m: N=0 E=90", goal)[0]
    assert "uses 90 m" in check("đông 90 m: N=0 E=90", goal)[0]
    assert check("đông 95 m: N=0 E=95", goal) == check("no numbers", goal) == []
    assert check("southwest 100 m: N=-70.71 E=-70.71", "0.1 km southwest") == []
    assert check("east 100 m: N=0 E=100", "a hundred metres east at 6 m") == []
    assert check("bắc 40 m: N=40 E=0", "tới bắc 40, đông 30 m") == []
    assert rules._miscopied_distance(dict(takeoff_alt_m=6), goal) == []


def test_wrong_new_zone_explains_only_a_failed_route():
    zones = [dict(north_m=26, east_m=43.5, radius_m=16), dict(north_m=-87, east_m=27.1875, radius_m=12)]
    request = dict(north_m=-55, east_m=87, alt_m=20, cruise_speed_mps=7, battery_pct=82, zones=zones,
                   waypoints=[dict(north_m=-87, east_m=87), dict(north_m=-87, east_m=0)])
    row = dict(input=request)
    sheet = {"kept": ["new zone, centre N=26.0 E=43.5, need 12 + 2 = 14"]}
    answer = dict(command="REROUTE", waypoints=request["waypoints"], sheet=sheet)
    assert "centre N=-87.0 E=27.2" in rules.reroute_violations(answer, row)[-1]
    assert rules.reroute_violations(dict(answer, command="RTL", waypoints=[]), row) == []
    keep = {"kept": [*sheet["kept"], "waypoint 1 N=-87 E=87: room 107.08, not negative: KEEP"],
            "decision": "RTL, no waypoint is kept"}
    issues = rules.reroute_violations(dict(answer, command="RTL", waypoints=[], sheet=keep), row)
    assert "keeps waypoint 1. " in issues[0] and "centre N=-87.0" in issues[1]
    detour = dict(keep, decision="RTL, no detour from waypoint 1 to home")
    assert rules.reroute_violations(dict(answer, command="RTL", waypoints=[], sheet=detour), row) == []
    right = {"kept": ["new zone, centre N=-87 E=27.2, need 12 + 2 = 14"]}
    assert not any("new zone" in i for i in rules.reroute_violations(dict(answer, sheet=right), row))


def test_a_blocked_leg_without_a_bend_is_named():
    """Sets 763301, 763310 and 763311: the sheet listed the way out and the way home, the route went around once."""
    from aeroforge.application.commander_rules import reroute_violations

    data = dict(north_m=0, east_m=0, zones=[dict(north_m=60, east_m=0, radius_m=12)], waypoints=[dict(north_m=100, east_m=0)],
                alt_m=10, battery_pct=99, cruise_speed_mps=5)
    out, home = "UAV to waypoint 1 by zone 1: from", "waypoint 1 to home by zone 1: from"
    once = [dict(north_m=60, east_m=-18), dict(north_m=100, east_m=0)]
    answer = dict(command="REROUTE", waypoints=once, sheet=dict(blocked=[out, home], bends=[out]))
    issues = reroute_violations(answer, dict(input=data))
    assert "no detour for waypoint 1 to home" in issues[1] and "zone_clearance" in issues[0]
    answer["sheet"]["bends"].append(home)
    assert not any("no detour" in s for s in reroute_violations(answer, dict(input=data)))
    answer["waypoints"] = [*once, dict(north_m=60, east_m=18)]
    answer["sheet"]["bends"].pop()
    assert not reroute_violations(answer, dict(input=data))  # A permitted route stands.


def test_merged_window_keeps_last_whole_second_and_separate_fraction():
    from aeroforge.skills.log_review import message

    data = roles.sample("AIRSPACE_CHANGE")
    table = re.sub(r"(?m)^(71,.*?,12,)[^,]+,", r"\g<1>11,", data["vehicle_log.csv"])
    data.update({"vehicle_log.csv": table, "commands.csv": "t_s,command,body\n0,SET_ZONES,{}\n"})
    answer = work_sheets.flight_review(data)
    assert (answer["label"], answer["time_s"]) == ("GPS_GLITCH", 71)
    assert [line.split()[0] for line in answer["sheet"]["gps_error_m"]][-2:] == ["61-71", "71.8"]
    expected = dict(windows="1-10, 11-20, 21-30, 31-40, 41-50, 51-60, 61-70, 71-71", **data)
    assert message(dict(input=data, goal="")) == json.dumps(dict(goal="", input=expected))


def test_only_selected_bend_and_failed_half_get_an_explanation():
    # Practice 763312#48. The first half was checked against both zones.
    request = dict(north_m=-.062, east_m=102.35, alt_m=14, battery_pct=86, cruise_speed_mps=5,
                   waypoints=[dict(north_m=0, east_m=189)],
                   zones=[dict(north_m=26, east_m=94.5, radius_m=14),
                          dict(north_m=0, east_m=165.375, radius_m=12)])
    leg = "waypoint 1 to home by zone 2: from N=0 E=189 to N=0 E=0"
    lines = [leg, "uN = 0, uE = -1: bend N = 0 - 19.43*(-1) = 19.43, bend E = 165.4 + 0 = 165.4",
             "start to bend: N 19.43, E -23.6", "zone 1: not positive: CLEAR", "zone 2: not negative: CLEAR"]
    points = [dict(north_m=-19.43, east_m=165.42), *request["waypoints"], dict(north_m=19.43, east_m=165.4)]
    answer = dict(command="REROUTE", waypoints=points, sheet=dict(blocked=[leg], bends=lines))

    def messages():
        return rules.reroute_violations(answer, dict(input=request))

    veto, detail = messages()
    assert veto.startswith("Leg 4 (zone_clearance)")
    assert "waypoint 1 to home: bend to end, zone 1 has no zone check" in detail
    assert "other side" in detail and not re.search(r"[NE]=|\d+\.\d+", detail)
    lines.extend(["bend to end: ...", "zone 2: not positive: CLEAR"])
    assert messages() == [veto, detail]
    lines.append("zone 1: negative: BLOCKING")
    assert "says BLOCKING but the route uses this bend" in messages()[1]
    lines[-1] = "zone 1: not positive: CLEAR"
    assert "says CLEAR despite" in messages()[1]
    # An earlier attempt must not supply or contradict the selected bend's checks.
    lines.extend([leg, "the other side: bend N = 18, bend E = 165.4", "start to bend: ..."])
    assert len(messages()) == 2
    points[-1]["north_m"] = -19.43
    assert messages() == []  # The sheet is unchanged. The route is now permitted.


def test_short_bend_checks_the_full_precision_route():
    # The centre is displayed at -14.1. The leg into waypoint 2 has only 14.0625 m of clearance.
    for n, base in [(-14.0625, "end"), (-15, "end"), (-60, "start"), (-59.9, "start"), (-59, "centre")]:
        data = dict(north_m=-74.9456, east_m=58.1466, cruise_speed_mps=5, alt_m=10, battery_pct=82,
                    waypoints=[dict(north_m=-75, east_m=75), dict(north_m=0, east_m=75)],
                    zones=[dict(north_m=-37.5, east_m=-22, radius_m=12), dict(north_m=n, east_m=75, radius_m=12)])
        sheet, route = work_sheets.reroute(rules.rounded(data))
        assert route["command"] == "REROUTE" and len(route["waypoints"]) == 3
        assert not rules.reroute_violations(dict(route, sheet=sheet), dict(input=data))
        assert f"base {base}" in sheet["bends"][1]
        assert sum(line.endswith("CLEAR") for line in sheet["bends"]) == 4


def test_plan_and_reroute_messages_fit_profile():
    from aeroforge.application.commander_calls import PRECISE
    from aeroforge.application.model_registry import ModelRegistry

    cap = ModelRegistry.load().entries[PRECISE].context_cap
    for name in ("uav_commander_plan", "uav_reroute"):
        role = load_named_role(name)
        tokens = re.findall(r"\d|[A-Za-z_]+|[^\sA-Za-z_\d]+", role.instruction)
        # Reserve space for public geometry and measured feedback as well as the full output budget.
        assert len(tokens) + 2048 <= role.model_budget.max_input_tokens
        assert len(tokens) + 2048 + role.model_budget.max_output_tokens <= cap
