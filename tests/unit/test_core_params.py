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
SITE = {"ceiling_m": 40, "radius_m": 300}
REGISTRY = json.loads((ROOT / "params.v2.json").read_bytes())
ACTIONS = ["NONE", "WARN", "HOLD", "RTL", "LAND"]

# Each pair overrides defaults with an accepted and a rejected configuration.
CASES: dict[str, tuple[params.Row, params.Row]] = {
    "FS_LINK_REQUIRED": ({"FS_LINK_ACTION": "HOLD"}, {"FS_LINK_ACTION": "WARN"}),
    "FS_BAT_REQUIRED": ({"FS_BAT_ACTION": "RTL"}, {"FS_BAT_ACTION": "HOLD"}),
    "GF_RESPONSE": ({"FS_FENCE_ACTION": "HOLD"}, {"FS_FENCE_ACTION": "WARN"}),
    "GF_SITE_RADIUS": ({}, {"GF_RADIUS_M": 301}),
    "GF_SITE_CEILING": ({"GF_CEILING_M": 40}, {"GF_CEILING_M": 41}),
    "BAT_ARM_ORDER": ({"BAT_LOW_PCT": 29}, {"BAT_LOW_PCT": 30}),
    "NAV_CLIMB_LIMIT": ({"NAV_CLIMB_MPS": 5}, {"NAV_CLIMB_MPS": 6}),
    "NAV_DESCENT_LIMIT": ({"NAV_DESCENT_MPS": 3}, {"NAV_DESCENT_MPS": 4}),
    "NAV_BRAKE_LIMIT": (
        {"NAV_BRAKE_MPS2": 5, "NAV_ACCEL_MPS2": 5},
        {"NAV_BRAKE_MPS2": 6, "NAV_ACCEL_MPS2": 5},
    ),
    "CASCADE_ROLL": ({"ATT_ROLL_P": 11}, {"ATT_ROLL_P": 12}),
    "CASCADE_PITCH": ({"ATT_PITCH_P": 11}, {"ATT_PITCH_P": 12}),
    "CASCADE_YAW": ({"ATT_YAW_P": 11}, {"ATT_YAW_P": 12}),
    "CASCADE_SIDE": ({"POS_SIDE_P": 1.9}, {"POS_SIDE_P": 2}),
    "CASCADE_ALONG": ({"POS_ALONG_P": 1.9}, {"POS_ALONG_P": 2}),
    "CASCADE_DOWN": ({"POS_D_P": 1.2}, {"POS_D_P": 1.3}),
}


def test_registry() -> None:
    rows = REGISTRY["params"]
    names = set(params.default_params())
    assert len(names) == len(rows) and 50 <= len(names) <= 120
    assert {p["group"] for p in rows} == set(
        "BAT FS GF NAV ARM RATE ATT POS VEL MOT EST".split()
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


def test_condition_and_chemistry() -> None:
    spec = vehicle.load(QUAD)
    assert not params.check({"GF_ENABLE": False, "FS_FENCE_ACTION": "NONE"}, spec, SITE)
    assert params.check({"FS_FENCE_ACTION": "NONE"}, spec, SITE)[0].id == "GF_RESPONSE"
    old = json.loads((ROOT / "params.v1.json").read_bytes())
    assert REGISTRY["chemistry"] == old["chemistry"], "sim6 batteries stay as they were"


@pytest.mark.parametrize(
    "name,value,code",
    [
        ("UNKNOWN", 1, "unknown_param"),
        ("ARM_MIN_SATS", True, "wrong_type"),
        ("ARM_MIN_SATS", 8.0, "wrong_type"),
        ("GF_ENABLE", 1, "wrong_type"),
        ("GF_RADIUS_M", float("nan"), "wrong_type"),
        ("GF_RADIUS_M", float("inf"), "wrong_type"),
        ("GF_RADIUS_M", False, "wrong_type"),
        ("FS_FENCE_ACTION", 1, "wrong_type"),
        ("FS_FENCE_ACTION", "STOP", "not_in_enum"),
        ("ARM_MIN_SATS", 3, "below_min"),
        ("ARM_MIN_SATS", 41, "above_max"),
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
    assert "NAV_CLIMB_MPS" in params.search("TỐC ĐỘ LEO", "vi")
    assert "NAV_CLIMB_MPS" in params.search("climb speed", "en")
    assert params.describe("GF_RADIUS_M", "vi") == params.meta("GF_RADIUS_M")["desc_vi"]
    params.meta("FS_FENCE_ACTION")["values"].clear()
    assert params.validate("FS_FENCE_ACTION", "RTL") == []
    for site in ({}, SITE | {"radius_m": True}, SITE | {"radius_m": float("nan")}):
        assert params.check({}, spec, site)[0].id == "invalid_context"


def test_messages_v2() -> None:
    old, new = (params.verified_json(f"messages.v{v}.json")["messages"] for v in (1, 2))
    assert set(new) - set(old) == {"FS_FENCE", "CLEAR_FENCE"} and {k: new[k] for k in old} == old
    assert all(row["vi"] and row["en"] for row in new.values())


def test_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = (ROOT / "MANIFEST.json").read_bytes()
    files = json.loads(raw)["files"]
    assert set(files) == {
        "params.v1.json",
        "params.v2.json",
        "AVS.v1.schema.json",
        "messages.v1.json",
        "messages.v2.json",
        "vehicles/quad_x_2kg.json",
        "vehicles/hexa_x_8kg.json",
    }
    for name, entry in files.items():
        data = (ROOT / name).read_bytes()
        assert entry == {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    (tmp_path / "MANIFEST.json").write_bytes(raw)
    (tmp_path / "params.v2.json").write_bytes(
        (ROOT / "params.v2.json").read_bytes().replace(b"BAT_LOW_PCT", b"BAT_BAD_PCT")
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
    overrides.write_text('{"FS_FENCE_ACTION":"NONE"}')
    result = subprocess.run(args, capture_output=True)
    assert (
        result.returncode == 1 and json.loads(result.stdout)[0]["id"] == "GF_RESPONSE"
    )
