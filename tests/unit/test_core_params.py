import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from aeroforge.core import params, vehicle

ROOT = params.CONTRACTS
QUAD = ROOT / "vehicles/quad_x_2kg.json"
SITE = {"max_obstacle_m": 40, "ceiling_m": 100, "radius_m": 200}
REGISTRY = json.loads((ROOT / "params.v1.json").read_bytes())
ACTIONS = ["NONE", "WARN", "HOLD", "RTL", "LAND"]

# Each pair overrides defaults with an accepted and a rejected configuration.
CASES: dict[str, tuple[params.Row, params.Row]] = {
    "BAT_THR_ORDER": ({"BAT_LOW_PCT": 16}, {"BAT_LOW_PCT": 15}),
    "BAT_CELL_COUNT": ({}, {"BAT_CELLS": 5}),
    "BAT_FULL_CHEM": ({}, {"BAT_FULL_V": 4.1}),
    "BAT_EMPTY_CHEM": ({}, {"BAT_EMPTY_V": 3}),
    "RTL_CLEARANCE": ({"RTL_MARGIN_M": 10}, {"RTL_MARGIN_M": 11}),
    "RTL_CEILING": ({"RTL_ALT_M": 95}, {"RTL_ALT_M": 96}),
    "GF_SITE_RADIUS": ({}, {"GF_RADIUS_M": 201}),
    "NAV_CRUISE_LIMIT": ({"NAV_CRUISE_MPS": 10}, {"NAV_CRUISE_MPS": 11}),
    "NAV_HSPEED_LIMIT": ({"NAV_MAX_HSPEED_MPS": 16}, {"NAV_MAX_HSPEED_MPS": 17}),
    "NAV_CLIMB_LIMIT": ({"NAV_CLIMB_MPS": 5}, {"NAV_CLIMB_MPS": 6}),
    "NAV_DESCENT_LIMIT": ({"NAV_DESCENT_MPS": 3}, {"NAV_DESCENT_MPS": 4}),
    "NAV_TILT_LIMIT": ({"NAV_TILT_DEG": 40}, {"NAV_TILT_DEG": 41}),
    "MOT_SPIN_ORDER": ({"MOT_SPIN_ARM": 0.06}, {"MOT_SPIN_ARM": 0.05}),
    "FS_LINK_REQUIRED": ({"FS_LINK_ACTION": "HOLD"}, {"FS_LINK_ACTION": "WARN"}),
    "FS_BAT_REQUIRED": ({"FS_BAT_ACTION": "RTL"}, {"FS_BAT_ACTION": "HOLD"}),
    "GF_RESPONSE": ({"GF_ACTION": "HOLD"}, {"GF_ACTION": "WARN"}),
    "NAV_TAKEOFF_CEILING": ({"NAV_TAKEOFF_ALT_M": 99}, {"NAV_TAKEOFF_ALT_M": 100}),
    "NAV_ACCEPT_RANGE": ({"NAV_ACCEPT_RADIUS_M": 199}, {"NAV_ACCEPT_RADIUS_M": 200}),
    "RTL_SPEED_LIMIT": ({"RTL_SPEED_MPS": 10}, {"RTL_SPEED_MPS": 11}),
}


def test_registry() -> None:
    rows = REGISTRY["params"]
    names = set(params.default_params())
    assert len(names) == len(rows) and 80 <= len(names) <= 120
    assert {p["group"] for p in rows} == set(
        "BAT FS GF RTL NAV ARM RATE ATT POS VEL MOT EST LINK".split()
    )
    for p in rows:
        name = p["name"]
        assert re.fullmatch(p["group"] + r"_[A-Z0-9]+(?:_[A-Z0-9]+)*", name)
        assert p["unit"] and isinstance(p["reboot_required"], bool)
        assert p["type"] in {"bool", "enum", "float", "int"}
        assert p["desc_vi"].strip() and p["desc_en"].strip()
        assert params.validate(name, p["default"]) == []
        if p["type"] == "enum":
            assert [v["value"] for v in p["values"]] == ACTIONS
            assert all(
                v["label_vi"].strip() and v["label_en"].strip() for v in p["values"]
            )
            assert p["default"] in ACTIONS
            assert p["min"] is p["max"] is None
        else:
            assert p["min"] <= p["default"] <= p["max"]
    rules = REGISTRY["constraints"]
    assert len(rules) == len(CASES)
    assert {r["id"] for r in rules} == CASES.keys()
    for r in rules:
        assert r["severity"] in ("error", "warning")
        assert r["msg_vi"].strip() and r["msg_en"].strip()
        assert r["params"] and set(r["params"]) <= names
        for key in ("offset", "when"):
            if isinstance(r.get(key), str):
                assert r[key] in r["params"]
        if "ctx" in r:
            value = {"site": SITE, "vehicle": vehicle.load(QUAD)}
            for key in r["ctx"].split("."):
                value = value[key]
        if "chemistry_field" in r:
            assert all(
                r["chemistry_field"] in row for row in REGISTRY["chemistry"].values()
            )
        if "allowed" in r:
            assert set(r["allowed"]) <= set(ACTIONS)


@pytest.mark.parametrize("path", sorted((ROOT / "vehicles").glob("*.json")))
def test_defaults(path: Path) -> None:
    assert params.check(params.default_params(), vehicle.load(path), SITE) == []


@pytest.mark.parametrize("rule", CASES)
def test_constraint(rule: str) -> None:
    good, bad = CASES[rule]
    spec = vehicle.load(QUAD)
    assert params.check(good, spec, SITE) == []
    (issue,) = params.check(bad, spec, SITE)
    assert issue.id == rule and issue.severity == "error"


def test_conditions_and_chemistry() -> None:
    spec = vehicle.load(QUAD)
    assert not params.check(
        {
            "GF_ENABLE": False,
            "GF_ACTION": "NONE",
            "GF_CEILING_ENABLE": False,
            "RTL_ALT_M": 100,
        },
        spec,
        SITE,
    )
    assert params.check({"GF_ACTION": "NONE"}, spec, SITE)[0].id == "GF_RESPONSE"
    assert (
        params.check({"NAV_ACCEPT_RADIUS_M": 0}, spec, SITE)[0].id == "NAV_ACCEPT_RANGE"
    )
    spec["battery"]["chemistry"] = "lion"
    assert params.check({}, spec, SITE)[0].id == "BAT_EMPTY_CHEM"
    assert not params.check({"BAT_EMPTY_V": 3}, spec, SITE)
    assert (
        params.check({"BAT_EMPTY_V": 3, "BAT_FULL_V": 4}, spec, SITE)[0].id
        == "BAT_FULL_CHEM"
    )


@pytest.mark.parametrize(
    "name,value,code",
    [
        ("UNKNOWN", 1, "unknown_param"),
        ("BAT_CELLS", True, "wrong_type"),
        ("BAT_CELLS", 6.0, "wrong_type"),
        ("GF_ENABLE", 1, "wrong_type"),
        ("BAT_FULL_V", float("nan"), "wrong_type"),
        ("BAT_FULL_V", float("inf"), "wrong_type"),
        ("BAT_FULL_V", False, "wrong_type"),
        ("GF_ACTION", 1, "wrong_type"),
        ("GF_ACTION", "STOP", "not_in_enum"),
        ("BAT_CELLS", 0, "below_min"),
        ("BAT_CELLS", 33, "above_max"),
    ],
)
def test_invalid(name: str, value: object, code: str) -> None:
    assert params.validate(name, value) == [code]
    (issue,) = params.check({name: value}, vehicle.load(QUAD), SITE)
    assert issue.id == code and issue.params == (name,)


def test_determinism_and_helpers() -> None:
    spec = vehicle.load(QUAD)
    overrides = {"GF_ENABLE": 0, "BAT_LOW_PCT": 5, "UNKNOWN": 1}
    issues = params.check(overrides, spec, SITE)
    assert issues == params.check(dict(reversed(overrides.items())), spec, SITE)
    assert params.diff({"a": 1, "b": 2}, {"a": 2, "c": 1}) == {
        "a": (1, 2),
        "b": (2, None),
        "c": (None, 1),
    }
    assert "BAT_CELLS" in params.search("NỐI TIẾP", "vi")
    assert "BAT_CELLS" in params.search("series cell", "en")
    assert params.describe("BAT_CELLS", "vi") == params.meta("BAT_CELLS")["desc_vi"]
    params.meta("GF_ACTION")["values"].clear()
    assert params.validate("GF_ACTION", "RTL") == []
    for site in ({}, SITE | {"radius_m": True}, SITE | {"radius_m": float("nan")}):
        assert params.check({}, spec, site)[0].id == "invalid_context"


def test_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = (ROOT / "MANIFEST.json").read_bytes()
    files = json.loads(raw)["files"]
    assert set(files) == {
        "params.v1.json",
        "AVS.v1.schema.json",
        "messages.v1.json",
        "vehicles/quad_x_2kg.json",
        "vehicles/hexa_x_8kg.json",
    }
    for name, entry in files.items():
        data = (ROOT / name).read_bytes()
        assert entry == {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    (tmp_path / "MANIFEST.json").write_bytes(raw)
    (tmp_path / "params.v1.json").write_bytes(
        (ROOT / "params.v1.json").read_bytes().replace(b"BAT_LOW_PCT", b"BAT_BAD_PCT")
    )
    monkeypatch.setattr(params, "CONTRACTS", tmp_path)
    params._index.cache_clear()
    params._registry.cache_clear()
    with pytest.raises(ValueError, match="integrity"):
        params.default_params()


def test_cli(tmp_path: Path) -> None:
    cmd = [sys.executable, "-m", "aeroforge.core", "params"]
    rows = json.loads(subprocess.check_output(cmd + ["list", "--group", "BAT"]))
    assert rows and all(row["group"] == "BAT" for row in rows)
    site = tmp_path / "site.json"
    site.write_text(json.dumps(SITE))
    overrides = tmp_path / "params.json"
    args = cmd + [
        "check",
        "--vehicle",
        str(QUAD),
        "--site",
        str(site),
        "--params",
        str(overrides),
    ]
    overrides.write_text("{}")
    assert json.loads(subprocess.check_output(args)) == []
    overrides.write_text('{"GF_ACTION":"NONE"}')
    result = subprocess.run(args, capture_output=True)
    assert (
        result.returncode == 1 and json.loads(result.stdout)[0]["id"] == "GF_RESPONSE"
    )
