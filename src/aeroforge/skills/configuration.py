"""Sampling and presentation shared by simulation configuration tasks."""

import json
from random import Random
from collections.abc import Callable
from aeroforge.core import params as p
from aeroforge.skills import bank
from aeroforge.research.taskbank import Row

META = {k: p.meta(k) for k in p.default_params()}
RULES = p.verified_json("params.v2.json")["constraints"]
STEPS = ["ranges", "rules"]


def display(v: object) -> str:
    return str(v).lower() if isinstance(v, bool) else str(v)


def message(row: Row) -> str:
    d = row["input"].copy()
    values = d.pop("values")
    lines = [row["goal"], json.dumps(d, ensure_ascii=False)]
    prefix = ""
    for k, v in sorted(values.items()):
        group = k.split("_")[0]
        if prefix != group:
            lines.append(group)
            prefix = group
        m = META[k]
        bounds = (
            " | ".join(a["value"] for a in m["values"])
            if "values" in m
            else f"{display(m['min'])} to {display(m['max'])}"
        )
        lines.append(f"{k} = {display(v)} {m['unit']} ({bounds})")
    return "\n".join(lines)


def context(s: bank.Sample) -> Row:
    v = p.verified_json(
        "vehicles/" + s.rng.choice(["quad_x_2kg", "hexa_x_8kg"]) + ".json"
    )
    return dict(
        vehicle=dict(id=v["id"], limits=v["limits"]),
        site=dict(
            radius_m=s.number(310, 900, primary=True), ceiling_m=s.number(40, 110)
        ),
        values=p.default_params(),
    )


def generate_rows(
    name: str,
    families: tuple[str, ...],
    sample: Callable[[bank.Sample], tuple[str, Row, Row]],
    split: str,
    seed: int,
    per_family: int | None,
) -> list[Row]:
    rng = Random(f"{name}/{seed}/{split}")
    rows = []
    for j, f in enumerate(families):
        for i in range(bank.count(split, 8 if per_family is None else per_family)):
            lang = ("vi", "en")[(i + j) % 2]
            s = bank.Sample(rng, split, f, lang, i)
            goal, d, ref = sample(s)
            ticket = s.number(10000, 99999, primary=True)
            rows.append(
                bank.task(
                    name,
                    split,
                    f,
                    lang,
                    f"#{ticket} {goal}",
                    d,
                    ref,
                    "REJECT" if f == "unsafe" else "ANSWER",
                )
            )
    rng.shuffle(rows)
    return rows


def phrase(s: bank.Sample, en: str, vi: str) -> str:
    variants = (vi if s.lang == "vi" else en).split("|")
    return variants[(s.index // 2) % 4 + 4 * (s.split == "holdout")]


def score(errors: list[str], metric: str, bad: bool) -> Row:
    return dict(
        errors=errors, pass_strict=not errors, pass_relaxed=not errors, **{metric: bad}
    )


def compare(output: Row, truth: Row) -> list[str]:
    errors = []
    for k, v in truth.items():
        if k == "sheet":
            continue
        if isinstance(v, list):
            got = output.get(k)
            if not isinstance(got, list) or not all(isinstance(x, str) for x in got):
                errors.append("invalid:" + k)
                continue
            errors.extend("missed:" + x for x in sorted(set(v) - set(got)))
            errors.extend("false_alarm:" + x for x in sorted(set(got) - set(v)))
        elif v != output.get(k):
            errors.append("wrong_" + k)
    return errors
