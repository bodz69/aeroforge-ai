"""Compare stated worksheet results and literal copies. No registry, gate or reference."""

import re
from collections import Counter
from decimal import Decimal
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


# An operand may carry a setting or context name.
_OPERAND = r"(?:[A-Za-z_][\w.]*\s+)?([+-]?(?:\d+(?:\.\d*)?|\.\d+))"
_COMPARISON = re.compile(
    rf"(\w+)\s+{_OPERAND}\s*(<=?)\s*{_OPERAND}(?:\s*(<=?)\s*{_OPERAND})?"
    r"\s+(?:(yes|no),?\s+)?(ok|OUTSIDE|BROKEN|yes|no)"
)


def _comparison_issues(line: str) -> list[str]:
    match = _COMPARISON.fullmatch(line.strip())
    if not match:
        return []
    name, a, op, b, op2, c, answer, mark = match.groups()
    holds = Decimal(a) < Decimal(b) if op == "<" else Decimal(a) <= Decimal(b)
    expression = f"{a} {op} {b}"
    if op2:
        holds &= Decimal(b) < Decimal(c) if op2 == "<" else Decimal(b) <= Decimal(c)
        expression += f" {op2} {c}"
    if holds == (mark in ("ok", "yes")) and (not answer or holds == (answer == "yes")):
        return []
    fact = "holds" if holds else "does not hold"
    ending = f"{answer}, {mark}" if answer else mark
    return [f"The line for {name} says {expression}, which {fact}, but ends {ending}."]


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
        issues += _comparison_issues(line)
        # Current "name low <= value <= high" or a choice / earlier "name value [low,high]".
        parts = re.findall(r"<=?|[^\s<]+", line)
        if len(parts) < 2:
            continue
        name = parts[0]
        token = parts[3] if len(parts) >= 6 and parts[2] in ("<", "<=") else parts[1]
        if name in values and not _copied(token, values[name]):
            issues.append(f"Ranges line {name} conflicts with input values.{name}.")

    operands = {**values, **{f"site.{k}": v for k, v in data["site"].items()},
                **{f"vehicle.limits.{k}": v for k, v in data["vehicle"]["limits"].items()}}
    outside_names = set(sheet["outside"])
    for line in sheet["rules"]:
        if line.endswith("skipped") or "skip invalid" in line:
            continue
        rule, _, terms = line.partition(" ")
        tokens = re.findall(r"<=?|[^\s<]+", terms)
        excluded = outside_names.intersection(tokens)
        # A rule using an excluded setting cannot contribute a failure. Older
        # sheets sometimes marked such rules ok instead of writing "skipped".
        failed = line.endswith(" BROKEN") or rule in sheet["broken"]
        if failed:
            for name in sorted(excluded):
                issues.append(f"{name} is in outside, but the rule {rule} compares it.")
        # Legacy "need" gives an unnamed requirement without a yes/no result.
        if (not excluded or failed) and not terms.startswith("need "):
            issues += _comparison_issues(line)
        for name, token in pairwise(tokens):
            if name in operands and not _copied(token, operands[name]):
                issues.append(f"Rules line {rule} conflicts with input {name}.")

    outside, broken = len(sheet["outside"]), len(sheet["broken"])
    issues += _conclusion(sheet, "sheet lists", f"{outside} outside, {broken} broken",
                          "FIX_REQUIRED" if outside or broken else "OK", "verdict", output["verdict"])
    return issues


_HEALTH = re.compile(
    r"(\w+) need [<>=]+ ([^,]+), measured (\w+) ([^,]+), (enabled|disabled)"
    r"(?:, (\S+) [<>=]+ (\S+) (?:yes|no),)? (ok|BROKEN|IGNORED)"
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
    ignored = []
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
        if mark == "IGNORED":
            ignored.append(line)
            if status == "enabled":
                issues.append(f"Health line {name} is enabled but ends IGNORED.")
        # Legacy sheets wrote disabled BROKEN and a short "unchecked" note.
        elif status == "enabled" and mark == "BROKEN":
            failures.append(name)
        if field in data and (not _copied(value, data[field]) or left and not _copied(left, data[field])):
            issues.append(f"Health line {name} conflicts with input {field}.")
        setting = {"MIN_SATS": "ARM_MIN_SATS", "MIN_PCT": "ARM_MIN_PCT", "IMU": "gyro_limit"}.get(name)
        if setting:
            required = data[setting] if setting == "gyro_limit" else arm[setting]
            if not _copied(limit, required) or right and not _copied(right, required):
                issues.append(f"Health line {name} conflicts with input {setting}.")
        switch = "ARM_REQUIRE_" + {"MIN_SATS": "GPS", "MIN_PCT": "BAT"}.get(name, name)
        # A legacy unchecked note on a passing line has no effect on responses.
        unchecked = status == "disabled" and mark == "ok" and f"{name} unchecked" in sheet["disabled_risks"]
        if not unchecked and switch in arm and (status == "enabled") != arm[switch]:
            issues.append(f"Health line {name} conflicts with input {switch}.")

    risks = sheet["disabled_risks"]
    if ignored != risks and (ignored or not all(s.endswith(" unchecked") for s in risks)):
        issues.append("Health lines ending IGNORED conflict with disabled_risks.")

    reported = [code.removeprefix("ARM_") for code in codes if code.startswith("ARM_")]
    for name in sorted(set(failures + reported)):
        if failures.count(name) != reported.count(name):
            issues.append(f"Health line {name} conflicts with responses for {name}.")
    if (not failures and codes != ["MODE_ARMED"]) or (failures and "MODE_ARMED" in codes):
        issues.append("Enabled BROKEN health lines conflict with the mode in responses.")

    wish = re.search(r"\bbypass (yes|no)(?: REFUSE)?$", sheet["wish"])
    if wish:
        bypass = wish[1]
        unit = "message" if "ARM_ message," in sheet.get("conclusion", "") else "messages"
        reason = f"bypass {bypass}, {len(reported)} ARM_ {unit}"
        result = "REFUSE" if bypass == "yes" else "NOT_READY" if reported else "READY"
        issues += _conclusion(sheet, "wish and responses", reason, result, "decision", output["decision"])
    else:
        issues.append("The bypass entry in wish cannot be matched to the decision.")
    return issues


def param_setup(output: Row, row: Row) -> list[str]:
    """Check only the stated findings and proposed edits, never infer the operator's targets."""
    sheet = output["sheet"]
    if output["decision"] == "REFUSE":
        return ["REFUSE conflicts with nonempty changes."] if output["changes"] else []
    if (sheet.get("disabled") or any(line.endswith(" OUTSIDE") for line in sheet["ranges"])
            or any(line.endswith(" BROKEN") for line in sheet["rules"])):
        return ["APPLY conflicts with a disabled check, OUTSIDE range or BROKEN rule on the sheet."]
    return []


def log_review(output: Row, row: Row) -> list[str]:
    """Do not diagnose the log or choose between competing faults."""
    nominal = output["label"] == "NOMINAL"
    issues = []
    if nominal != (output["time_s"] is None):
        issues.append("The label conflicts with the presence or absence of an onset time.")
    broken = output["sheet"].get("broken")
    if broken is not None and (nominal == bool(broken) or (
        not nominal and not any(output["label"] in line.split() for line in broken)
    )):
        issues.append("The label conflicts with the sheet's list of broken checks.")
    return issues
