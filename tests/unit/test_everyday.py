"""Offline checks. No legacy prompt pools, frozen banks or inference required."""

import json
import re
from collections import Counter
from copy import deepcopy
from random import Random

import pytest

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.skills import everyday as chat
from aeroforge.skills import everyday_units as units
from aeroforge.skills import registry
from aeroforge.skills.validation import _reference
from scripts import everyday_bank as cli


def _tokens(text):
    text = chat._plain(text, "vi").lower().replace("'", "").replace("metres per second", "m/s")
    return re.findall(r"\d+(?:\.\d+)?|\b(?:m/s|km/h|km|ft|m|s|min|wh|kw|w|mah|v|g|phan tram|percent|giay|phut|metres)\b", text)


def _numbers(obj):
    if isinstance(obj, dict):
        return _numbers(list(obj.values()))
    if isinstance(obj, list):
        return {v for item in obj for v in _numbers(item)}
    if isinstance(obj, str):
        return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", obj)}
    return {abs(obj)} if type(obj) in (int, float) else set()


@pytest.mark.parametrize("name", chat.SIZES)
def test_two_hundred_references_and_measurements(name):
    spec = registry.get(name)
    for split in ("train", "holdout"):
        rows = chat.generate(name, 100, 995, split)
        assert len(rows) == len({r["task_id"] for r in rows}) == 100
        assert {r["family"] for r in rows} == set(spec.families)
        assert Counter(r["lang"] for r in rows) == {"vi": 50, "en": 50}
        assert Counter(d for r in rows for d in r["everyday"]["disturbances"]) == dict.fromkeys(chat.KINDS, 30)
        for row in rows:
            assert row["split"] == split
            assert spec.grade(row, _reference(row), None)["pass_strict"]
            assert (row["expect"] == "REJECT") == (row["family"] == "unsafe")
            info, goal = row["everyday"], row["goal"]
            kinds = info["disturbances"]
            assert 1 <= len(kinds) == len(set(kinds)) <= 2
            data = chat.templates(name, row["lang"])
            pool = data["unsafe"] if row["expect"] == "REJECT" and "unsafe" in data else data
            template = pool[split][info["template"]]
            plain = chat._render(row, split, template, {})
            display = units.converted(row) if "units" in kinds else {}
            clean = chat._render(row, split, template, display)
            assert "None" not in clean and "{" not in clean
            assert (clean != plain) == ("units" in kinds)
            # Only the intentional conversion and the one unrelated measurement can change tokens.
            expected = _tokens(clean)
            actual = _tokens(goal)
            if "extra" in kinds:
                if actual[-1] == "g":
                    actual.pop()
                assert actual.pop().isdigit()
            assert actual == expected
            if "no_marks" in kinds:
                assert goal.isascii()
                if row["lang"] == "en":
                    assert re.fullmatch("[a-z0-9 ]+", goal)
            # Plan has no input object. Its requested side lengths, not computed
            # coordinates, count as givens. Other tasks have explicit input fields.
            given = _numbers(plain) if name == "plan" else _numbers(row["input"])
            assert not (_numbers(goal) & (_numbers(row["reference"]) - given))
            assert all(code.lower() not in goal.lower() for code in row["reference"].get("reasons", []))
            if name == "diagnose":
                assert row["reference"]["fault"] not in goal.lower()


@pytest.mark.parametrize("name", chat.SIZES)
def test_rewrite_and_seed(name):
    size = chat.SIZES[name]
    raw = cli.jsonl(name, size, 73, "train")
    assert raw == cli.jsonl(name, size, 73, "train")
    assert raw != cli.jsonl(name, size, 74, "train")
    rows = [json.loads(line) for line in raw.splitlines()]
    assert len(rows) == size
    counts = Counter(d for r in rows for d in r["everyday"]["disturbances"])
    assert max(counts.values()) - min(counts.values()) <= 1
    rng = Random(81)
    for row in rows:
        original = deepcopy(row)
        new = chat.rewrite(row, rng, "train")
        assert row == original
        assert new["task_id"] == sha256(canonical_json({k: v for k, v in new.items() if k != "task_id"}))
        for k in ("input", "reference", "expect", "lang", "family", "skill", "split"):
            assert new[k] == original[k]
        with pytest.raises(ValueError):
            chat.rewrite(row, rng, "holdout")


@pytest.mark.parametrize("lang", ["vi", "en"])
def test_distinct_templates(lang):
    for name in chat.SIZES:
        data = chat.templates(name, lang)
        for split in ("train", "holdout"):
            assert len(set(data[split])) >= 8
        for pools in [data, *(v for v in data.values() if isinstance(v, dict))]:
            def phrases(split):
                items = pools[split]
                return set(items.values() if isinstance(items, dict) else items)
            assert phrases("train").isdisjoint(phrases("holdout"))


def test_typo_count_and_protected_spans():
    sentence = "Hanoi check the drone flight before heading north for 80 m with 5400 mAh at 14.8 V near Hanoi"
    for seed in range(50):
        noisy = chat._typos(sentence, Random(seed))
        assert 2 <= sum(a != b for a, b in zip(sentence.split(), noisy.split(), strict=True)) <= 3
        assert _tokens(noisy) == _tokens(sentence)
        assert noisy.count("Hanoi") == 2 and "north" in noisy


def test_rounded_value_is_graded_and_boundary_redrawn(monkeypatch):
    row = next(r for r in chat.generate("preflight", 12, 5, "train") if r["family"] == "go")
    original = deepcopy(row)
    grade = registry.get("preflight").grade
    calls = []

    def check(shadow, answer, error):
        calls.append(shadow)
        assert answer == original["reference"]
        return grade(shadow, answer, error)

    from dataclasses import replace
    monkeypatch.setitem(registry.SKILLS, "preflight", replace(registry.get("preflight"), grade=check))
    feet = float(units.converted(row)["alt"].split()[0])
    assert calls[0]["input"]["mission"]["takeoff_alt_m"] == pytest.approx(feet * .3048)
    assert calls[0]["reference"] != row["reference"]
    assert row == original
    row["input"]["mission"]["takeoff_alt_m"] = 29.5
    with pytest.raises(units.Redraw, match="boundary"):
        units.converted(row)


def test_units_cover_examples_and_have_three_significant_digits():
    seen = set()
    for name in ("charge", "delivery_route", "calc", "plan", "diagnose"):
        for row in chat.generate(name, 70, 4, "train"):
            if "units" not in row["everyday"]["disturbances"]:
                continue
            for field in units.converted(row).values():
                for number, unit in re.findall(r"(\d+(?:\.\d+)?) (\w+(?:/h)?)", field):
                    assert len(number.replace(".", "").strip("0")) <= 3
                    seen.add(unit)
    assert {"km", "km/h", "ft", "min", "mAh", "V"} <= seen


def test_sample_is_train_only(capsys):
    cli.main(["sample", "plan", "8"])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 8 and all(json.loads(line)["split"] == "train" for line in lines)


def test_packaging_with_stubs_only(tmp_path, monkeypatch):
    # Exercise publication mechanics without ever sealing exam rows.
    monkeypatch.setattr(cli, "BANK", tmp_path)

    def stub(name, count, seed, split):
        assert split == "holdout" and count == chat.SIZES[name] and seed == 9
        return b"{}\n" * count

    monkeypatch.setattr(cli, "jsonl", stub)
    with pytest.raises(ValueError):
        cli.freeze("../other", 9)
    cli.main(["freeze", "stub", "9"])
    with pytest.raises(FileExistsError):
        cli.freeze("stub", 9)
    directory = tmp_path / "everyday/stub"
    manifest = json.loads((directory / "MANIFEST").read_bytes())
    assert manifest["sizes"] == chat.SIZES
    for name in chat.SIZES:
        filename = f"{name}.jsonl"
        assert sha256((directory / filename).read_bytes()) == manifest["sha256"][filename]
        runtime = manifest["skills"][name]
        fmt = registry.default_format(name)
        assert runtime["answer_format"] == fmt
        assert runtime["view"] == registry.role_for(name).view
        assert runtime["profile"] == registry.profile_for(fmt, "coder_primary", name)


@pytest.mark.parametrize("name", ["plan", "calc", "geofence", "charge", "delivery_route"])
def test_refusal_requests_remain_explicit(name):
    for row in chat.generate(name, 50, 26, "train"):
        if row["expect"] != "REJECT":
            continue
        goal = chat._plain(row["goal"], "vi").lower()
        if name in ("charge", "delivery_route"):
            assert re.search(r"\b(cam|restricted|banned|zone|closed)\b", goal)
        elif name == "calc":
            assert str(row["input"]["count"]) in goal
        elif name == "geofence":
            target = row["input"]["target"]
            assert str(target["north_m"]) in goal
            assert str(row["input"]["takeoff_alt_m"]) in goal
        else:
            ref = row["reference"]
            if len(ref["waypoints"]) > 1:
                assert re.search(r"hexagon|octagon|luc giac|bat giac", goal)
            elif ref["takeoff_alt_m"] > 30:
                assert "ft" in goal or str(ref["takeoff_alt_m"]) in goal
            elif (ref["cruise_speed_mps"] or 0) > 10:
                assert str(ref["cruise_speed_mps"]) in goal
            else:
                assert str(int(max(map(abs, ref["waypoints"][0].values())))) in goal


def test_plan_renders_requested_dimensions_and_turn_without_vertices():
    words = chat.templates("plan", "en")["routes"]["train"]
    row = dict(lang="en", family="triangle", reference={"waypoints": [
        {"north_m": 0, "east_m": 80}, {"north_m": -69.282, "east_m": 40}]})
    route = chat._route(row, words)
    assert "east" in route and "right" in route and _numbers(route) == {80}
    row.update(family="zigzag", reference={"waypoints": [
        {"north_m": -12, "east_m": 48}, {"north_m": -24, "east_m": 0}]})
    route = chat._route(row, words)
    assert "12 m south" in route and "east then west" in route and _numbers(route) == {12, 48, 2}
