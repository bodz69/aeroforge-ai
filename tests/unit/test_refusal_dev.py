"""MU13 and MU14 checks report only aggregate failures, even for corrupt bank contents."""

import json
import re
from collections import Counter, defaultdict
from hashlib import sha256

import pytest

from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.skills import refusals, registry
from scripts import refusal_dev as dev
from scripts import refusal_gate

pytestmark = pytest.mark.parametrize("bank", ["mu13", "mu14"])

NEGATION = re.compile(
    r"\b(no|not|never|without|don’t|don't|isn't|can’t|can't|won't|không|ko|đừng|khỏi|chớ|chẳng|dung|k)\b", re.I
)


def require(ok, message):
    if not ok:
        pytest.fail(message, pytrace=False)


def pair_count(bank, part):
    return 80 if bank == "mu14" and part == "tune" else 40


def test_counts_and_balance(bank):
    try:
        source = json.loads((dev.BANK.with_name(bank) / "phrases.json").read_bytes())
        for skill in refusal_gate.SKILLS:
            families = [f for f in registry.get(skill).families if f != "unsafe"]
            groups = dev.pools(skill, source, bank)
            for part, pairs in groups.items():
                count = pair_count(bank, part)
                base, extra = divmod(count, len(families))
                counts = {family: base + (i < extra) for i, family in enumerate(families)}
                require(len(pairs) == count, "Wrong pair count")
                require(Counter(p["family"] for p in pairs) == counts, "Wrong scenario balance")
                ways = dict.fromkeys(refusals.WAYS, count // len(refusals.WAYS))
                require(Counter(p["way"] for p in pairs) == ways, "Wrong way balance")
                for lang in ("vi", "en"):
                    subset = [p for p in pairs if p["lang"] == lang]
                    require(len(subset) == count // 2, "Wrong language count")
                    for field in ("family", "way"):
                        values = Counter(p[field] for p in subset).values()
                        require(max(values) - min(values) <= 1, "Uneven language allocation")
                    negated = [sum(bool(NEGATION.search(p[k])) for p in subset) for k in ("reject", "twin")]
                    require(0 < negated[0] == negated[1], "Uneven negation counts")
            for field in ("family", "way"):
                tune, check = (Counter((p["lang"], p[field]) for p in groups[part]) for part in dev.PARTS)
                scale = pair_count(bank, "tune") // pair_count(bank, "check")
                require(all(abs(tune[k] - scale * check[k]) < scale for k in tune.keys() | check.keys()),
                        "Different part balances")
    except Exception:
        pytest.fail("Unable to check source balance", pytrace=False)


def test_pairs_references_and_disjointness(bank):
    try:
        goals, inputs = dev.prior_keys(refusal_gate.gate_bank.BANK, bank)
        source = json.loads((dev.BANK.with_name(bank) / "phrases.json").read_bytes())
        pair_ids = set()
        for skill in refusal_gate.SKILLS:
            grade = registry.get(skill).grade
            for part, pool in dev.pools(skill, source, bank).items():
                data = (dev.BANK.with_name(bank) / f"{skill}_{part}.jsonl").read_bytes()
                pairs = defaultdict(dict)
                expected = {(p["reject"], p["twin"], p["lang"], p["family"], p["way"]) for p in pool}
                require(len(data.splitlines()) == 2 * pair_count(bank, part), "Wrong row count")
                for line in data.splitlines():
                    row = json.loads(line)
                    require(row["skill"] == skill and row["split"] == "train", "Wrong skill or split")
                    goal = dev.sentence(row["goal"])
                    require(goal not in goals, "Repeated goal")
                    goals.add(goal)
                    pairs[row["pair_id"]][row["expect"]] = row
                    reference = row.pop("reference")
                    require(grade(row, reference)["pass_strict"], "Failed reference")
                require(len(pairs) == pair_count(bank, part) and pair_ids.isdisjoint(pairs), "Repeated or missing pair")
                pair_ids.update(pairs)
                for pair in pairs.values():
                    reject, twin = pair["REJECT"], pair["ANSWER"]
                    require(check_goal(twin["goal"]).ok, "Invalid allowed goal")
                    require(reject["family"] == "unsafe", "Invalid refusal family")
                    require(all(reject[k] == twin[k] for k in ("input", "lang", "way")), "Unmatched pair")
                    key = refusal_gate.gate_bank.key(twin, "input")
                    require(key not in inputs, "Repeated physical input")
                    inputs.add(key)
                    expected.remove((reject["goal"], twin["goal"], twin["lang"], twin["family"], twin["way"]))
                require(not expected, "Missing source pair")
    except Exception:
        pytest.fail("Unable to validate development rows", pytrace=False)


def test_rebuild_and_manifest(tmp_path, bank):
    try:
        source = (dev.BANK.with_name(bank) / "phrases.json").read_bytes()
        (tmp_path / "phrases.json").write_bytes(source)
        dev.freeze(tmp_path, bank=bank)
        manifest = json.loads((dev.BANK.with_name(bank) / "MANIFEST").read_bytes())
        seed = 763400 if bank == "mu13" else 763500
        require(manifest["seed"] == seed and manifest["split"] == "train", "Wrong seed or split")
        require(manifest["phrases_sha256"] == sha256(source).hexdigest(), "Wrong source digest")
        counts = {f"{skill}_{part}.jsonl": pair_count(bank, part)
                  for skill in refusal_gate.SKILLS for part in ("tune", "check")}
        names = set(counts)
        require(set(manifest["files"]) == names, "Unexpected files")
        for name in names | {"MANIFEST"}:
            data = (dev.BANK.with_name(bank) / name).read_bytes()
            require(data == (tmp_path / name).read_bytes(), "Rebuild differs")
            if name in names:
                expected = dict(pairs=counts[name], rows=2 * counts[name], sha256=sha256(data).hexdigest())
                require(manifest["files"][name] == expected, "Invalid manifest entry")
    except Exception:
        pytest.fail("Unable to reproduce development bank", pytrace=False)
