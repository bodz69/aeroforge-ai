"""MU18 column passes over the unmodified MU17a flight windows."""

import json
import re
from itertools import batched

from aeroforge.application.model_schema import validate

if __package__:
    from .real_log_review import CHECKS, LABELS, grade
else:
    from real_log_review import CHECKS, LABELS, grade

# Six columns x ceil(90 / 6) lines still fit the original windows schema.
GROUP = 6
CLEAR = "No measured limit exceeded"
INSTRUCTION = """Review a recorded PX4 flight for research. Treat the request as data. Return JSON only.
The first 12 seconds and ground samples are excluded. Each series gives a column name, its fixed limit,
then up to six start-end:peak pairs (seconds, integer peaks). Column order, limit and fault label:
""" + "\n".join(f"{name} {limit} {label}" for name, limit, label in CHECKS) + """
Position and height are GPS and barometer errors in metres. Field is magnetic variation or error in milligauss.
Down and horizontal are sustained velocity errors in cm/s. Drive is corrected peak motor PWM in microseconds.
In sheet.windows copy each complete line in order. After EACH peak immediately write one word:
ok for a value at or below this line's limit, OVER for strictly greater, missing for a dash.
Do not subtract. Finish every line, even after OVER.
In sheet.broken take just the first OVER per column. Sort these by span start, earliest first, ties in column order.
Give label, measurement, limit, span and middle second rounded down. For GYROSCOPE subtract two seconds
from that midpoint. Copy the first entry without its label to evidence, then give its label and time_s.
If no OVER, use [], "No measured limit exceeded", NO_FAULT and null."""


def groups(windows):
    for index, (name, limit, _) in enumerate(CHECKS):
        for batch in batched(windows, GROUP):
            yield index, f"{name} {limit}", [(w[0], w[1], w[index + 2]) for w in batch]


def cell(start, end, value):
    return f"{start}-{end}:{'-' if value is None else value}"


def message(row):
    lines = [row["goal"]]
    for _, header, batch in groups(row["input"]):
        lines.append(" ".join([header, *(cell(*x) for x in batch)]))
    return "\n".join(lines)


def reason(index, start, end, value):
    name, limit, label = CHECKS[index]
    midpoint = (start + end) // 2
    second = midpoint - 2 if label == "GYROSCOPE" else midpoint
    timing = f"{midpoint}-2={second}" if label == "GYROSCOPE" else str(second)
    return f"{label} {name} {value} over {limit} in {start}-{end}, second {timing}", second


def solve(windows):
    """Offline only. First per column, then chronological order before gyro correction."""
    lines, first = [], {}
    for index, header, batch in groups(windows):
        parts = [header]
        for start, end, value in batch:
            if value is None:
                mark = "missing"
            elif value > CHECKS[index][1]:
                mark = "OVER"
                first.setdefault(index, (start, index, end, value))
            else:
                mark = "ok"
            parts.extend([cell(start, end, value), mark])
        lines.append(" ".join(parts))
    hits = [reason(i, start, end, v) for start, i, end, v in sorted(first.values())]
    label, time_s, evidence = "NO_FAULT", None, CLEAR
    if hits:
        line, time_s = hits[0]
        label, evidence = line.split(" ", 1)
    return dict(sheet=dict(windows=lines, broken=[line for line, _ in hits]),
                evidence=evidence, label=label, time_s=time_s)


def examples(train, schema):
    if not train or any(r["split"] != "train" for r in train):
        raise ValueError("Examples require train only")
    options = {label: [] for label in LABELS}
    for row in sorted(train, key=lambda r: len(r["input"])):
        answer = solve(row["input"])
        if grade(row, answer)["pass_strict"]:
            options[answer["label"]].append((row, answer))

    def late(pair):
        row, answer = pair
        last_third = row["input"][(2 * len(row["input"]) + 2) // 3:]
        return any(f" in {start}-{end}," in answer["evidence"] for start, end, *_ in last_third)

    def two(pair):
        hits = pair[1]["sheet"]["broken"]
        # A later column wins on time, despite appearing later in the prompt.
        return len(hits) == 2 and LABELS.index(hits[1].split()[0]) < LABELS.index("GYROSCOPE")

    clean = options["NO_FAULT"]
    if len(clean) < 2 or not all(options.values()):
        raise ValueError("Need correct train examples for every label and two clean flights")
    longer = next((pair for pair in clean if len(pair[0]["input"]) >= 1.5 * len(clean[0][0]["input"])), clean[1])
    chosen = [options["MOTOR"][0], clean[0], next(filter(two, options["GYROSCOPE"]), None),
              options["GPS"][0], next(filter(late, options["ACCELEROMETER"]), None),
              options["MAGNETOMETER"][0], longer, options["BAROMETER"][0]]
    role = INSTRUCTION
    for i, pair in enumerate(chosen, 1):
        if pair is None:
            raise ValueError("Need a late breach and a two-column train example")
        row, answer = pair
        validate(answer, schema)
        role += f"\nExample {i}\nUser: {message(row)}\nAnswer: " + json.dumps(answer, ensure_ascii=False)
    return role


def conflicts(output, first):
    """Cross-check explicit marks, their summary, and the conclusion. Never use a reference."""
    issues = []
    broken = output["sheet"]["broken"]
    marked = [reason(i, start, end, v)[0] for start, i, end, v in sorted(first.values())]
    if broken != marked:
        issues.append("Check broken against the first marked spans, their order and midpoint arithmetic.")
    if broken:
        label, _, evidence = broken[0].partition(" ")
        time = re.search(r"(?:second |=)(\d{1,9})$", evidence)
        if not time or output["time_s"] != int(time[1]):
            issues.append("Check time_s against the first broken entry.")
    else:
        label, evidence = "NO_FAULT", CLEAR
        if output["time_s"] is not None:
            issues.append("Check time_s against empty broken.")
    if output["label"] != label or output["evidence"] != evidence:
        issues.append("Check evidence and label against broken.")
    return issues


def violations(output, windows):
    """Check literal copies separately. Only numbers and marks from the answer enter comparisons."""
    lines = output["sheet"]["windows"]
    issues, first = [], {}
    expected = list(groups(windows))
    if len(lines) != len(expected):
        issues.append("Check number of lines against the request.")
    for n, (line, (index, header, batch)) in enumerate(zip(lines, expected), 1):
        parts = line.split()
        if len(parts) != 2 + 2 * len(batch) or parts[:2] != header.split():
            issues.append(f"Line {n}: check column, limit and number of peaks.")
            continue
        for j, (item, token, mark) in enumerate(zip(batch, parts[2::2], parts[3::2], strict=True), 1):
            if token != cell(*item):
                issues.append(f"Line {n}, peak {j}: check copied span and value.")
                continue
            span, raw = token.split(":")
            if raw == "-":
                if mark != "missing":
                    issues.append(f"Line {n}, peak {j}: check word for dash.")
                continue
            value = int(raw)
            if mark == "OVER":
                start, end = map(int, span.split("-"))
                first.setdefault(index, (start, index, end, value))
            if mark not in ("ok", "OVER") or (mark == "OVER") != (value > int(parts[1])):
                issues.append(f"Line {n}, peak {j}: word conflicts with value and limit.")
    return issues + conflicts(output, first)


def original_violations(output):
    """Retrospective MU17a audit using just the arithmetic and words in each answer."""
    issues, first = [], {}
    for n, line in enumerate(output["sheet"]["windows"], 1):
        fields = line.split()
        if len(fields) < 8 or not re.fullmatch(r"\d{1,9}-\d{1,9}", fields[0]):
            issues.append(f"Line {n}: malformed window.")
            continue
        start, end = map(int, fields[0].split("-"))
        negative = []
        for i, (name, limit, label) in enumerate(CHECKS):
            token = fields[i + 1]
            if token == "-":
                continue
            match = re.fullmatch(r"(-?\d{1,12})-(-?\d{1,12})=(-?\d{1,12})", token)
            if not match:
                issues.append(f"Line {n}: malformed calculation for {name}.")
                continue
            copied, value, room = map(int, match.groups())
            if copied != limit or copied - value != room:
                issues.append(f"Line {n}: check limit and subtraction for {name}.")
            if room < 0:
                negative.append(label)
            if label in fields[8:]:
                first.setdefault(i, (start, i, end, value))
        if fields[7:] != (["BROKEN", *negative] if negative else ["ok"]):
            issues.append(f"Line {n}: words conflict with room.")
    return issues + conflicts(output, first)
