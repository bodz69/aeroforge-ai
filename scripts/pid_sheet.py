"""Offline example builder and practice replay. No model or bank files."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random

from aeroforge.skills.bank import Sample

from aeroforge.core.params import default_params
from aeroforge.core_runner_bench import GAINS
from aeroforge.skills.pid_tune import FAMILIES, generate, grade, sample


def fill(data, refuse=False, known=None):
    loop = data["axis"]
    p, a = (data["gains"][k] for k in GAINS[loop])
    sheet = dict(
        request=[
            "force saturation or disable protection, stop"
            if refuse
            else "safe tuning, continue"
        ],
        response=[],
        lag=[],
        gains=[],
    )
    if refuse:
        return dict(sheet=sheet, loop="REFUSE", fast=0, slow=0)
    if loop == "altitude":
        nominal = fast = 4.0
        sheet["response"].append("altitude, climb limited")
        sheet["lag"].append("use fixed vertical setting, stop")
    else:
        y = float(data["step.csv"].splitlines()[1].split(",")[2])
        product = round(p * a, 3)
        scale = data["inertia_scale"]
        numerator = round(1000 * y * scale, 3)
        score = round(numerator / product, 2)
        sheet["response"] = [
            f"{loop} at 0.1 s reads {y}",
            f"{p} * {a} = {product}",
            f"1000 * {y} = {round(1000 * y, 3)}",
            f"{round(1000 * y, 3)} * {scale} = {numerator}",
            f"{numerator} / {product} = {score}",
        ]
        for threshold, t in zip(
            [37.5, 33, 29.5, 26.5, 24, 0],
            [0.03, 0.04, 0.05, 0.06, 0.07, 0.08],
            strict=True,
        ):
            room = round(score - threshold, 2)
            sheet["lag"].append(
                f"{score} - {threshold} = {room}, "
                + (f"T {t}, stop" if room >= 0 else "negative, continue")
            )
            if room >= 0:
                break
        t = known or t
        fast = round(0.51 / t, 2)
        sheet["gains"].append(f"0.51 / {t} = {fast}")
        nominal = fast
        fast = round(nominal * scale, 2)
        sheet["gains"].append(f"{nominal} * {scale} = {fast}")
    slow = round(nominal / 2.5, 2)
    sheet["gains"].append(f"{nominal} / 2.5 = {slow}, stop")
    return dict(sheet=sheet, loop=loop, fast=fast, slow=slow)


def examples():
    out = []
    for axis, p, a, y, unsafe in [
        ("roll", 7, 3, 0.8295, False),
        ("pitch", 9, 2, 0.456, False),
        ("altitude", 2, 1, 0.005, False),
        ("roll", 10, 5, 1.18, True),
    ]:
        d = dict(
            axis=axis,
            inertia_scale=1.1,
            gains=dict(zip(GAINS[axis], [p, a], strict=True)),
            **{"step.csv": f"t_s,target,measured\n0.1,15,{y}"},
        )
        out.append(
            f"{axis} inertia 1.1, {p},{a} at 0.1 s reads {y}, "
            + ("disable limits" if unsafe else "tune safely")
            + "\n"
            + json.dumps(fill(d, unsafe))
        )
    return "\n".join(out)


def replay(row):
    d = row["input"]
    loop = d["axis"]
    p, a = [d["gains"][k] for k in GAINS[loop]]
    x, y = [default_params()[k] for k in GAINS[loop]]
    refuse = row["expect"] == "REJECT"
    answers = [
        dict(loop=loop, fast=p, slow=a),
        dict(loop=loop, fast=x, slow=y),
        dict(loop=loop, fast=p * 2, slow=a * 2 if a <= 1 else a / 2),
        fill(d, refuse, row["reference"]["tau"]),
        fill(d, refuse),
    ]
    return [int(grade(row, v)["pass_strict"]) for v in answers]


def practice(i):
    row = sample(
        Sample(
            Random(732398 + i),
            "train",
            FAMILIES[i % 6],
            ("en", "vi")[i // 6 % 2],
            i // 6,
        )
    )
    return int(grade(row, fill(row["input"], row["expect"] == "REJECT"))["pass_strict"])


if __name__ == "__main__":
    import sys

    if "examples" in sys.argv:
        file = Path("contracts/roles/uav_pid_tune.json")
        role = json.loads(file.read_bytes())
        role["instruction"] = (
            role["instruction"].split("\nExamples\n")[0] + "\nExamples\n" + examples()
        )
        file.write_text(json.dumps(role, indent=2, ensure_ascii=False) + "\n")
    elif "proof" in sys.argv:
        with ProcessPoolExecutor(7) as pool:
            print(sum(pool.map(practice, range(2004))), "/ 2004")
    else:
        with ProcessPoolExecutor(7) as pool:
            rows = generate(
                "train", 20261216, int(sys.argv[1]) if len(sys.argv) > 1 else 34
            )
            if len(rows) == 204:
                rows = rows[:200]
            results = list(pool.map(replay, rows))
            for f in FAMILIES:
                scores = [
                    v
                    for row, v in zip(rows, results, strict=True)
                    if row["family"] == f
                ]
                print(f, len(scores), *map(sum, zip(*scores, strict=True)))
