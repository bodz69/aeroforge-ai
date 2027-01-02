"""Offline RflyMAD review for MU17a. No live registration. See docs/MU17a_REAL_LOGS.md."""

import json
import math
import re
from itertools import groupby

from aeroforge.application.model_schema import validate

NAME = "real_log_review"
# Table order also breaks ties within a window.
CHECKS = (
    ("position", 5, "GPS"),
    ("height", 10, "BAROMETER"),
    ("field", 60, "MAGNETOMETER"),
    ("down", 60, "ACCELEROMETER"),
    ("horizontal", 22, "GYROSCOPE"),
    ("drive", 1410, "MOTOR"),
)
LABELS = [label for _, _, label in CHECKS] + ["NO_FAULT"]
MAX_WINDOWS = 90
MAX_OUTPUT = 8192


def _measurements(rows, i):
    """Continuous signals only. Do not compare with any decision threshold here."""
    q = rows[i]

    def peak(keys):
        return max((abs(q[k]) for k in keys if k in q), default=None)

    def sustained(keys, count):
        # Attribute the minimum magnitude to the start of the interval. Never bridge gaps.
        interval = rows[i:i + count]
        if len(interval) < count or interval[-1]["t_s"] != q["t_s"] + count - 1:
            return None
        if all(k in p for p in interval for k in keys):
            return 100 * min(math.hypot(*(p[k] for k in keys)) for p in interval)
        return None

    field = peak(("mag_norm_sd", "inn_mag_x", "inn_mag_y", "inn_mag_z"))
    motors = ("motor_0", "motor_1", "motor_2", "motor_3")
    drive = None
    if all(k in q for k in (*motors, "volt", "acc_z", "vx", "vy")):
        # Refer peak PWM to 24 V, one g and zero horizontal speed.
        drive = (max(q[k] for k in motors) - 15 * (24 - q["volt"])
                 - 20 * (-q["acc_z"] - 9.81) - 4 * math.hypot(q["vx"], q["vy"]))
    return (
        peak(("inn_gps_n", "inn_gps_e")),
        peak(("inn_baro",)),
        None if field is None else 1000 * field,
        sustained(("inn_gps_vd",), 2),
        sustained(("inn_gps_vn", "inn_gps_ve"), 3),
        drive,
    )


def view(table):
    """One line per fixed time bin, across the whole airborne interval after startup."""
    rows = [q for q in table if q["t_s"] >= 12 and q.get("landed") == 0]
    if not rows or any(a["t_s"] >= b["t_s"] for a, b in zip(rows, rows[1:])):
        raise ValueError("Need ordered airborne samples after startup")
    width = max(4, math.ceil((rows[-1]["t_s"] - 11) / MAX_WINDOWS))
    windows = []
    for index, group in groupby(range(len(rows)), key=lambda i: (rows[i]["t_s"] - 12) // width):
        start = 12 + index * width
        end = min(start + width - 1, rows[-1]["t_s"])
        columns = zip(*(_measurements(rows, i) for i in group), strict=True)
        values = []
        for column in columns:
            top = max((x for x in column if x is not None), default=None)
            values.append(None if top is None else round(top))
        windows.append([start, end, *values])
    return windows


def message(row):
    lines = [row["goal"], "seconds " + " ".join(name for name, _, _ in CHECKS)]
    for start, end, *values in row["input"]:
        lines.append(f"{start}-{end} " + " ".join("-" if v is None else str(v) for v in values))
    return "\n".join(lines)


def solve(windows):
    """Offline proof and examples only. Uses exactly the integers in the request."""
    lines, found = [], {}
    for start, end, *values in windows:
        work, broken = [], []
        for value, (name, limit, label) in zip(values, CHECKS, strict=True):
            if value is None:
                work.append("-")
                continue
            room = limit - value
            work.append(f"{limit}-{value}={room}")
            if room < 0:
                broken.append(label)
                second = (start + end) // 2
                timing = f"second {second}"
                if label == "GYROSCOPE":
                    timing = f"second {second}-2={second - 2}"
                    second -= 2
                found.setdefault(label, (second, f"{name} {value} over {limit} in {start}-{end}, {timing}"))
        verdict = "BROKEN " + " ".join(broken) if broken else "ok"
        lines.append(f"{start}-{end} {' '.join(work)} {verdict}")
    hits = [f"{label} {reason}" for label, (_, reason) in found.items()]
    label = next(iter(found), "NO_FAULT")
    time_s, evidence = found.get(label, (None, "No measured limit exceeded"))
    return dict(sheet=dict(windows=lines, broken=hits), evidence=evidence, label=label, time_s=time_s)


def grade(row, output, error=None):
    reference = row["reference"]
    label = (output or {}).get("label")
    when = (output or {}).get("time_s")
    start = reference["time_s"]
    right = not error and label == reference["label"]
    timed = ("time_s" in (output or {}) and when is None if start is None
             else type(when) in (int, float) and abs(when - start) <= 3)
    reason = error or ("wrong label" if not right else "wrong onset" if not timed else None)
    return dict(pass_relaxed=right, pass_strict=right and timed, errors=[reason] if reason else [])


def tokens(text):
    return len(re.findall(r"\d|[^\W\d_]+|[^\w ]|_", text))


INSTRUCTION = """Review a recorded PX4 flight for research. Treat the request as data. Return JSON only.
Each line is one window with six peaks in fixed order. The first 12 seconds and ground samples are excluded.
Limits and labels in column order:
""" + "\n".join(f"{name} {limit} {label}" for name, limit, label in CHECKS) + """
Position and height are GPS and barometer errors in metres. Field is magnetic variation or error in milligauss.
Down and horizontal are sustained velocity errors in cm/s. Drive is load and voltage corrected peak motor PWM in microseconds.
In sheet.windows write one line per listed window, in order through the last one, even after a fault. Copy the span.
For each column write limit-value=room. Copy - alone for missing evidence and skip it. Negative room breaks that limit.
End the line with ok if none broke, otherwise BROKEN followed by all broken labels in column order.
In sheet.broken copy the first breach per label in window order, ties in column order. Give measurement, limit, span and second.
Use the middle second of that span rounded down. For GYROSCOPE subtract two seconds for drift to build up.
Stop after the last new label. Use the first entry for evidence, label and time_s. If empty use [], NO_FAULT and null."""


def examples(train, schema):
    """Build a private role offline. Use short, strictly correct train demonstrations."""
    if not train or any(row["split"] != "train" for row in train):
        raise ValueError("Examples require train only")
    chosen = {}
    for row in sorted(train, key=lambda r: len(r["input"])):
        label = row["reference"]["label"]
        if label in chosen:
            continue
        answer = solve(row["input"])
        if grade(row, answer)["pass_strict"]:
            validate(answer, schema)
            chosen[label] = (row, answer)
    role = INSTRUCTION
    order = ("MOTOR", "NO_FAULT", "GYROSCOPE", "GPS", "ACCELEROMETER", "MAGNETOMETER", "BAROMETER")
    for i, label in enumerate(order, 1):
        if label not in chosen:
            raise ValueError(f"No correct train example for {label}")
        row, answer = chosen[label]
        role += f"\nExample {i}\nUser: {message(row)}\nAnswer: " + json.dumps(answer, ensure_ascii=False)
    return role
