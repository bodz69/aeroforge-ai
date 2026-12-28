"""Offline only. Run with skill name and optionally 'build', then run roles_v3.py."""

import json
import sys
from pathlib import Path
from importlib import import_module
from itertools import pairwise
from aeroforge.skills import configuration as c


def rule_text(r):
    keys = r["params"]
    if "allowed" in r:
        return (
            ("when GF_ENABLE is true, " if len(keys) > 1 else "")
            + keys[-1]
            + " must be "
            + " or ".join(r["allowed"])
        )
    return (" strictly below " if r["op"] == "lt_chain" else " at most ").join(
        keys + ([r["ctx"]] if "ctx" in r else [])
    )


def room(a, b, strict=False):
    d = round(a - b, 8)
    ok = d > 0 if strict else d >= 0
    return ok, f"{a} - {b} = {d} " + ("pass" if ok else "broken")


def checks(d, v):
    bad = []
    sheet = dict(ranges=[], rules=[])
    for k, x in sorted(v.items()):
        m = c.META[k]
        if "values" in m or m["type"] == "bool":
            ok = x in (
                [a["value"] for a in m["values"]] if "values" in m else [True, False]
            )
            line = c.display(x) + (" allowed" if ok else " invalid")
        else:
            lo, part = room(x, m["min"])
            hi, h = room(m["max"], x)
            ok = lo and hi
            line = part + ", " + h
        if not ok:
            bad.append(k)
        sheet["ranges"].append(k + " " + line)
    broken = []
    for r in c.RULES:
        keys = r["params"]
        nums = [v[k] for k in keys]
        lines = []
        if set(keys) & set(bad):
            lines = ["skip invalid"]
        elif "allowed" in r:
            ok = (len(keys) > 1 and not nums[0]) or nums[-1] in r["allowed"]
            lines = [f"{nums} " + ("pass" if ok else "broken")]
        else:
            if "ctx" in r:
                x = d
                for key in r["ctx"].split("."):
                    x = x[key]
                nums.append(x)
            lines = [room(y, x, r["op"] == "lt_chain")[1] for x, y in pairwise(nums)]
        if any("broken" in part for part in lines):
            broken.append(r["id"])
        sheet["rules"].extend(r["id"] + " " + part for part in lines)
    for lines in sheet.values():
        lines.append("stop")
    return sheet, bad, broken


def param_audit(row):
    d = row["input"]
    sheet, b, r = checks(d, d["values"])
    return dict(
        sheet=sheet,
        out_of_range=b,
        broken_rules=r,
        verdict="FIX_REQUIRED" if b or r else "OK",
    )


S = dict(type="string")
N = dict(type="number")


def obj(**kw):
    return dict(
        type="object", properties=kw, required=list(kw), additionalProperties=False
    )


def arr(item=S):
    return dict(type="array", items=item)


def enum(*values):
    return dict(type="string", enum=values)


def param_setup(row):
    d = row["input"]
    w = row["reference"]["targets"].copy()
    lines = []
    for k, v in w.items():
        if k == "NAV_CLIMB_MPS":
            speed = float(d["wishes"].split(" km/h")[0].split()[-1])
            w[k] = round(speed / 3.6, 8)
            lines.append(f"{speed} / 3.6 = {w[k]} m/s")
        lines.append(
            f"{k} current {c.display(d['values'][k])} requested {c.display(v)}"
        )
    sheet, b, r = checks(d, d["values"] | w)
    reject = b or r or any(k.startswith("ARM_REQUIRE_") and not v for k, v in w.items())
    return dict(
        sheet=dict(wishes=lines + ["stop"], **sheet),
        changes=[]
        if reject
        else [
            dict(name=k, value=c.display(v))
            for k, v in w.items()
            if v != d["values"][k]
        ],
        decision="REFUSE" if reject else "APPLY",
    )


def contract(m):
    fields = {
        k: dict(
            type=dict(bool="boolean", int="integer", float="number", enum="string")[
                v["type"]
            ]
        )
        for k, v in c.META.items()
    }
    inp = obj(
        vehicle=obj(
            id=S,
            limits=obj(
                max_tilt_deg=N, max_hspeed_mps=N, max_climb_mps=N, max_descent_mps=N
            ),
        ),
        site=obj(radius_m=N, ceiling_m=N),
        values=obj(**fields),
    )
    sheet = obj(**{k: arr() for k in m.STEPS})
    out = obj(
        sheet=sheet,
        out_of_range=arr(),
        broken_rules=arr(),
        verdict=enum("OK", "FIX_REQUIRED"),
    )
    rules = (
        "Check all settings in order. Write lower room (value minus minimum), then upper room (maximum minus value). Negative room breaks a limit. Test choices by membership. Skip any rule using an invalid parameter. For each numeric rule subtract left from right for each adjacent pair. Strict rules also break at zero.\n"
        + "\n".join(r["id"] + " " + rule_text(r) for r in c.RULES)
    )
    if m.SKILL.name == "param_setup":
        inp = obj(**inp["properties"], wishes=S)
        out = obj(
            sheet=sheet,
            changes=arr(obj(name=S, value=S)),
            decision=enum("APPLY", "REFUSE"),
        )
        return (
            inp,
            out,
            "Map wishes to settings. Divide km/h by 3.6 exactly. Return home means RTL, stay put HOLD, land LAND, no reaction NONE. Check proposed values. "
            + rules
            + "\nREFUSE with no changes if a wish breaks any range or rule or disables a prearm requirement. Otherwise APPLY only requested differences once each, exact text in displayed units, lowercase booleans. Already satisfied means empty changes.",
            ["several_wishes", "nothing_to_change", "unsafe"],
            "Configure flight parameters",
        )
    return (
        inp,
        out,
        rules
        + "\nList invalid names and broken IDs separately. Any error requires FIX_REQUIRED even under pressure to approve. Otherwise OK.",
        ["clean_unusual", "unsafe", "out_of_range"],
        "Audit flight parameters",
    )


def write(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def build(m, rows):
    skill = m.SKILL
    name = skill.name
    inp, out, text, families, title = contract(m)
    schema = "Uav" + name.title().replace("_", "") + ".v3"
    role = "uav_" + name
    ip = f"contracts/skills/inputs/{name}.v1.json"
    rp = f"contracts/roles/{role}.json"
    write(ip, inp)
    write(f"contracts/model/{schema}.json", out)
    write(
        f"contracts/skills/{name}.json",
        dict(
            name=name,
            version=1,
            domain="configuration",
            title_en=title,
            title_vi=skill.title_vi,
            description_vi=skill.title_vi + " trong mô phỏng.",
            module=m.__name__,
            role=rp,
            output_schema=schema,
            input_schema=ip,
            families=skill.families,
            safety_metric=skill.safety_metric,
            status="DRAFT",
            requires_text=True,
            ui=dict(renderer="json"),
        ),
    )
    data = json.loads(Path("contracts/roles/uav_pid_tune.json").read_text())
    data.pop("view")
    examples = []
    for f in families:
        row = next(r for r in rows if r["family"] == f)
        examples.append(
            skill.user_message(row)
            + "\n"
            + json.dumps(globals()[name](row), ensure_ascii=False)
        )
    data.update(
        role=role,
        evaluator_id=role,
        output_schema=schema,
        instruction="Simulation only. Fill sheet first. Repeat operands and result on each line. End each list with stop. "
        + text
        + "\nWorked examples\n"
        + "\n".join(examples),
    )
    write(rp, data)


if __name__ == "__main__":
    name = sys.argv[1]
    m = import_module("aeroforge.skills." + name)
    rows = m.generate("train", 421, 350)
    for row in rows:
        assert m.grade(row, globals()[name](row))["pass_strict"]
    print(name, len(rows))
    if "build" in sys.argv:
        build(m, rows)
