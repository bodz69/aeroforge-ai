"""Build examples and prove the printed method on practice flights only."""

import json
import re
from pathlib import Path
from collections import Counter
from aeroforge.skills import log_review as skill
from aeroforge.skills.telemetry import column_view
from aeroforge.skills.base import user_message
from build_commander_roles import (
    obj,
    LIST,
    NUMBER,
    TEXT,
    POINT,
    DIAGNOSE,
    sample,
    sheets,
)


def build():
    root = Path(__file__).resolve().parents[1] / "contracts"

    def save(path, value):
        (root / path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")

    output = obj(
        sheet=obj(**dict.fromkeys(skill.STEPS, LIST)),
        evidence=TEXT,
        label=dict(type="string", enum=skill.FAMILIES),
        time_s=dict(type=["number", "null"]),
    )
    save("model/UavLogReview.v3.json", output)
    inputs = obj(
        mission=obj(
            takeoff_alt_m=NUMBER,
            cruise_speed_mps=NUMBER,
            home_tolerance_m=NUMBER,
            waypoints=dict(type="array", items=POINT, minItems=1, maxItems=5),
        ),
        wind=obj(
            north_mps=NUMBER, east_mps=NUMBER, gust_sigma_mps=NUMBER, gust_tau_s=NUMBER
        ),
        vehicle=TEXT,
        **{"commands.csv": TEXT, "vehicle_log.csv": TEXT},
    )
    save("skills/inputs/log_review.v1.json", inputs)
    role = json.loads((root / "roles/uav_flight_review.json").read_text())
    text = DIAGNOSE.replace("ceil(duration / 240)", "1").replace(
        "NOMINAL and 0", "NOMINAL and null"
    )
    text += """
Count later SET_ZONES even off route. Room is zero minus count, use first update second or zero if absent. Steady wind tilts the craft and loads one side a little more. Gusts make isolated peaks. Low initial charge alone is fine.
For each of the last two checks show the first adjacent pair with both rooms negative, otherwise the pair with the largest smaller value. Stop after that pair. For rate_rms_dps use 60 minus rate, two negatives mean BAD_TUNING from START. For motors subtract lowest mean command percent from highest each second, then 7 minus spread. Two negatives mean WEAK_MOTOR from the first of those seconds. Report onset within three seconds. Correct label alone earns partial credit."""
    for label in (
        "NOMINAL",
        "BATTERY_DROP",
        "AIRSPACE_CHANGE",
        "BAD_TUNING",
        "WEAK_MOTOR",
    ):
        d = sample(label)
        d["commands.csv"] += "0.1,START,{}\n"
        lines = d["vehicle_log.csv"].splitlines()
        lines[0] += (
            ",tilt_deg,rate_rms_dps,motor_0_pct,motor_1_pct,motor_2_pct,motor_3_pct"
        )
        for i in range(1, 4):
            rate = 75 if i == 2 or i == 3 and label == "BAD_TUNING" else 3
            high = 75 if i > 1 and label == "WEAK_MOTOR" else 65
            lines[i] += f",8,{rate},{high},65,65,65"
        d["vehicle_log.csv"] = "\n".join(lines) + "\n"
        text += (
            "\nUser: "
            + column_view(json.dumps(dict(goal="", input=d)))
            + "\nAnswer: "
            + json.dumps(sheets.log_review(d), separators=(",", ":"))
        )
    role.update(
        role="uav_log_review",
        evaluator_id="uav_log_review",
        output_schema="UavLogReview.v3",
        instruction=text,
    )
    save("roles/uav_log_review.json", role)


def prove(size, seed=20261216):
    from aeroforge.skills.registry import role_for

    instruction = role_for("log_review").instruction
    counts = Counter()
    largest = bound = 0
    for row in skill.generate("train", seed, size):
        message = instruction + "\n" + column_view(user_message(row))
        bound = max(bound, len(message.encode()))
        largest = max(largest, len(re.findall(r"\d|[^\W\d_]+|[^\w ]|_", message)))
        for method, ans in [
            ("nominal", dict(label="NOMINAL", time_s=None)),
            ("sheet", sheets.log_review(row["input"])),
        ]:
            counts[row["family"], method] += skill.grade(row, ans)["pass_strict"]
    for f in skill.FAMILIES:
        print(f, counts[f, "nominal"], counts[f, "sheet"], size)
    print("largest estimate", largest, "UTF-8 upper bound", bound)
    assert (
        bound + 8192 < 32768
        and sum(counts[f, "sheet"] for f in skill.FAMILIES) >= 0.95 * 8 * size
    )


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        prove(*map(int, sys.argv[1:]))
    else:
        build()
