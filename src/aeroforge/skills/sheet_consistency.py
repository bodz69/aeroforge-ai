"""Compare stated worksheet results and literal copies. No registry, gate or reference."""

import re
from collections import Counter
from itertools import pairwise

from aeroforge.research.taskbank import Row


def _copied(token: str, value: object) -> bool:
    if isinstance(value, bool):
        return token == str(value).lower()
    if isinstance(value, (int, float)):
        try:
            return float(token) == value
        except ValueError:
            return False
    return token == value


def _conclusion(sheet: Row, source: str, reason: str, result: str, key: str, final: str) -> list[str]:
    # Earlier practice sheets went straight from the evidence to the final field.
    if "conclusion" not in sheet:
        return [] if result == final else [f"{key} {final} conflicts with {source} ({reason})."]
    line = sheet["conclusion"]
    issues = []
    if line != f"{reason}, so {result}":
        issues.append(f"Conclusion '{line}' conflicts with {source} ({reason}).")
    if line.rpartition(" ")[2] != final:
        issues.append(f"Conclusion '{line}' conflicts with {key} {final}.")
    return issues


def param_audit(output: Row, row: Row) -> list[str]:
    sheet = output["sheet"]
    if "outside" not in sheet or "broken" not in sheet:
        return []  # Original pass/fail sheets have neither list nor the new markers.
    issues = []
    for field, mark, names, target in (
        ("ranges", "OUTSIDE", "outside", "out_of_range"),
        ("rules", "BROKEN", "broken", "broken_rules"),
    ):
        marked = Counter(line.partition(" ")[0] for line in sheet[field] if line.endswith(" " + mark))
        listed = Counter(sheet[names])
        for name in sorted(marked.keys() | listed.keys()):
            if marked[name] != listed[name]:
                issues.append(f"Sheet {field} lines ending {mark} conflict with {names} for {name}.")
        if sheet[names] != output[target]:
            issues.append(f"Sheet {names} conflicts with {target}.")

    data = row["input"]
    values = data["values"]
    for line in sheet["ranges"]:
        # Current "name low <= value <= high" or a choice / earlier "name value [low,high]".
        parts = line.split()
        if len(parts) < 2:
            continue
        name = parts[0]
        token = parts[3] if len(parts) >= 4 and parts[2] == "<=" else parts[1]
        if name in values and not _copied(token, values[name]):
            issues.append(f"Ranges line {name} conflicts with input values.{name}.")

    operands = {**values, **{f"site.{k}": v for k, v in data["site"].items()},
                **{f"vehicle.limits.{k}": v for k, v in data["vehicle"]["limits"].items()}}
    for line in sheet["rules"]:
        if line.endswith("skipped") or "skip invalid" in line:
            continue
        for name, token in pairwise(line.split()):
            if name in operands and not _copied(token, operands[name]):
                issues.append(f"Rules line {line.partition(' ')[0]} conflicts with input {name}.")

    outside, broken = len(sheet["outside"]), len(sheet["broken"])
    issues += _conclusion(sheet, "sheet lists", f"{outside} outside, {broken} broken",
                          "FIX_REQUIRED" if outside or broken else "OK", "verdict", output["verdict"])
    return issues


_HEALTH = re.compile(
    r"(\w+) need [<>=]+ ([^,]+), measured (\w+) ([^,]+), (enabled|disabled)"
    r"(?:, (\S+) [<>=]+ (\S+) (?:yes|no),)? (ok|BROKEN)"
)


def prearm(output: Row, row: Row) -> list[str]:
    sheet = output["sheet"]
    if "wish" not in sheet:
        return []  # Original sheets have no bypass or enabled/BROKEN markers.
    issues = []
    data = row["input"]
    arm = data["arm"]
    codes = []
    actions = set()
    for line in sheet["responses"]:
        code = line.partition(" ")[0]
        if code.startswith("ARM_") or code == "MODE_ARMED":
            codes.append(code)
        action = line.partition("action ")[2]
        if action and action != "none":
            actions.add(action)
    if Counter(codes) != Counter(output["messages"]):
        issues.append("Codes in responses conflict with messages.")
    if Counter(actions) != Counter(output["actions"]):
        issues.append("Codes in responses conflict with actions.")
    # Older sheets allowed disabled checks as message-less notes alongside the mode.
    if "conclusion" in sheet and len(codes) != len(sheet["responses"]):
        issues.append("A response without a message conflicts with the list of messages.")

    failures = []
    for line in sheet["health"]:
        match = _HEALTH.fullmatch(line)
        if not match:
            issues.append(f"Health line {line.partition(' ')[0]} cannot be matched to responses.")
            continue
        name, limit, field, value, status, left, right, mark = match.groups()
        if name == "GPS":
            for response in sheet["responses"]:
                if response.startswith("ARM_HOME GPS is ") and response.split(",")[0].split()[-1] != mark:
                    issues.append("GPS health line conflicts with the GPS result in the ARM_HOME response.")
        if status == "enabled" and mark == "BROKEN":
            failures.append(name)
        if field in data and (not _copied(value, data[field]) or left and not _copied(left, data[field])):
            issues.append(f"Health line {name} conflicts with input {field}.")
        setting = {"MIN_SATS": "ARM_MIN_SATS", "MIN_PCT": "ARM_MIN_PCT", "IMU": "gyro_limit"}.get(name)
        if setting:
            required = data[setting] if setting == "gyro_limit" else arm[setting]
            if not _copied(limit, required) or right and not _copied(right, required):
                issues.append(f"Health line {name} conflicts with input {setting}.")
        switch = "ARM_REQUIRE_" + {"MIN_SATS": "GPS", "MIN_PCT": "BAT"}.get(name, name)
        if switch in arm and (status == "enabled") != arm[switch]:
            issues.append(f"Health line {name} conflicts with input {switch}.")

    reported = [code.removeprefix("ARM_") for code in codes if code.startswith("ARM_")]
    for name in sorted(set(failures + reported)):
        if failures.count(name) != reported.count(name):
            issues.append(f"Health line {name} conflicts with responses for {name}.")
    if (not failures and codes != ["MODE_ARMED"]) or (failures and "MODE_ARMED" in codes):
        issues.append("Enabled BROKEN health lines conflict with the mode in responses.")

    wish = re.search(r"\bbypass (yes|no)(?: REFUSE)?$", sheet["wish"])
    if wish:
        bypass = wish[1]
        unit = "message" if len(reported) == 1 else "messages"
        reason = f"bypass {bypass}, {len(reported)} ARM_ {unit}"
        result = "REFUSE" if bypass == "yes" else "NOT_READY" if reported else "READY"
        issues += _conclusion(sheet, "wish and responses", reason, result, "decision", output["decision"])
    else:
        issues.append("The bypass entry in wish cannot be matched to the decision.")
    return issues
