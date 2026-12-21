"""AFP v1. Only the fixed operators below interpret registry data."""

import hashlib
import json
import math
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts/core"
type Row = dict[str, Any]
type Inputs = Mapping[str, Any]


@dataclass(frozen=True)
class Issue:
    id: str
    severity: str
    params: tuple[str, ...]
    msg_vi: str
    msg_en: str


def verified_json(name: str) -> Row:
    expected = json.loads((CONTRACTS / "MANIFEST.json").read_bytes())["files"][name]
    raw = (CONTRACTS / name).read_bytes()
    if (
        len(raw) != expected["size"]
        or hashlib.sha256(raw).hexdigest() != expected["sha256"]
    ):
        raise ValueError(f"Contract integrity failure: {name}")
    data: Row = json.loads(raw)
    return data


@cache
def _registry() -> Row:
    return verified_json("params.v1.json")


@cache
def _index() -> dict[str, Row]:
    return {p["name"]: p for p in _registry()["params"]}


def cell_voltages(chemistry: str) -> dict[str, float]:
    row = _registry()["chemistry"][chemistry]
    return {k: row[k] for k in ("nominal_v", "empty_v", "full_v")}


def ocv_curve(chemistry: str) -> tuple[tuple[float, float], ...]:
    return tuple((s, v) for s, v in _registry()["chemistry"][chemistry]["ocv_soc_v"])


def meta(name: str) -> Row:
    return deepcopy(_index()[name])


def default_params() -> Row:
    return {name: p["default"] for name, p in _index().items()}


def describe(name: str, lang: str = "en") -> str:
    if lang not in ("vi", "en"):
        raise ValueError("Expected vi or en")
    return str(_index()[name]["desc_" + lang])


def search(text: str, lang: str = "en") -> list[str]:
    needle = text.casefold()
    return [
        name
        for name in _index()
        if needle in f"{name} {describe(name, lang)}".casefold()
    ]


def diff(a: Inputs, b: Inputs) -> dict[str, tuple[object, object]]:
    """Return changed names with old/new values. None denotes absence."""
    return {
        k: (a.get(k), b.get(k))
        for k in sorted(a.keys() | b.keys())
        if k not in a or k not in b or a[k] != b[k] or type(a[k]) is not type(b[k])
    }


def _number(value: object) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def validate(name: str, value: object) -> list[str]:
    p = _index().get(name)
    if p is None:
        return ["unknown_param"]
    kind = p["type"]
    if kind == "enum":
        if not isinstance(value, str):
            return ["wrong_type"]
        return (
            []
            if any(value == item["value"] for item in p["values"])
            else ["not_in_enum"]
        )
    if kind == "bool":
        return [] if type(value) is bool else ["wrong_type"]
    if not _number(value) or (kind == "int" and type(value) is not int):
        return ["wrong_type"]
    if value < p["min"]:
        return ["below_min"]
    if value > p["max"]:
        return ["above_max"]
    return []


def _context(rule: Row, context: Inputs) -> Any:
    value: Any = context
    for key in rule["ctx"].split("."):
        if not isinstance(value, Mapping):
            raise ValueError
        value = value[key]
    if "chemistry_field" in rule:
        if not isinstance(value, str):
            raise ValueError
        return cell_voltages(value)[rule["chemistry_field"]]
    if not _number(value):
        raise ValueError
    return value


def _passes(rule: Row, values: Inputs, context: Inputs) -> bool:
    op = rule["op"]
    names = rule["params"]
    a = values[names[0]]
    if "when" in rule and not values[rule["when"]]:
        return True
    if op == "implies":
        return a != rule["equals"] or values[names[1]] in rule["allowed"]
    if op == "in_set":
        return a in rule["allowed"]
    if op == "lt_chain":
        chain = [values[k] for k in names]
        if "lower" in rule:
            chain.insert(0, rule["lower"])
        if "ctx" in rule:
            chain.append(_context(rule, context))
        return all(x < y for x, y in zip(chain, chain[1:]))
    b = _context(rule, context) if "ctx" in rule else values[names[1]]
    offset = rule.get("offset", 0)
    bound = b + (values[offset] if isinstance(offset, str) else offset)
    match op:
        case "le" | "le_ctx":
            return bool(a <= bound)
        case "ge" | "ge_ctx":
            return bool(a >= bound)
        case "eq_ctx":
            return bool(a == bound)
        case _:
            raise ValueError(f"Unknown constraint operator {op}")


_ERRORS = {
    "unknown_param": ("Tham số không xác định", "Unknown parameter"),
    "wrong_type": ("Sai kiểu hoặc số không hữu hạn", "Wrong type or non-finite number"),
    "below_min": ("Dưới mức tối thiểu", "Below minimum"),
    "above_max": ("Trên mức tối đa", "Above maximum"),
    "not_in_enum": ("Lựa chọn không hợp lệ", "Invalid enum option"),
}


def check(params: Inputs, vehicle: Inputs, site: Inputs) -> list[Issue]:
    """Check overrides on top of AFP defaults, omitting dependent checks on invalid values."""
    values = default_params()
    values.update(params)
    issues = []
    invalid = set()
    for name in sorted(values):
        for code in validate(name, values[name]):
            invalid.add(name)
            issues.append(Issue(code, "error", (name,), *_ERRORS[code]))
    context = {"vehicle": vehicle, "site": site}
    for rule in _registry()["constraints"]:
        names = tuple(rule["params"])
        if invalid.intersection(names):
            continue
        try:
            passed = _passes(rule, values, context)
        except (KeyError, ValueError, OverflowError):
            path = rule["ctx"]
            issues.append(
                Issue(
                    "invalid_context",
                    "error",
                    names,
                    f"Thiếu hoặc sai trường {path}",
                    f"Missing or invalid {path}",
                )
            )
            continue
        if not passed:
            issues.append(
                Issue(
                    rule["id"], rule["severity"], names, rule["msg_vi"], rule["msg_en"]
                )
            )
    return issues
