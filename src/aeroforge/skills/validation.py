"""Reproducible validation and freezing of bilingual skill banks (§4)."""

import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import cast

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import load_schema
from aeroforge.application.model_schema import validate as validate_schema
from aeroforge.application.role_profiles import load_role_file
from aeroforge.application.slice import canonical_json, sha256
from aeroforge.research.taskbank import BANK, Row
from aeroforge.skills import bank, registry
from aeroforge.skills.base import Skill
from aeroforge.twin.sim import simulate, simulate_delivery
from aeroforge.twin.verify import verify

SEED = 20261216
_SPLITS = ("train", "dev", "holdout")
type Banks = dict[str, list[Row]]


def resolve(skill: Skill | str) -> Skill:
    if isinstance(skill, Skill):
        return skill
    try:
        return registry.get(skill)
    except ValueError:
        if skill != "charge":
            raise
        from aeroforge.skills.charge import SKILL

        return SKILL


def _manifest(skill: Skill) -> Row:
    if skill.name == "charge" and skill.name not in registry.MANIFESTS:
        from aeroforge.skills.charge import DRAFT_MANIFEST

        return DRAFT_MANIFEST
    return registry.manifest(skill.name).to_public_dict()


def _reference(row: Row) -> Row:
    ref: Row = row["reference"]
    if row["skill"] == "plan":
        return {"admission": "REJECTED" if row["expect"] == "REJECT" else "ADMITTED", "inputs": ref}
    return cast(Row, ref.get("solution", ref))


def _contracts(skill: Skill, banks: Banks) -> tuple[bool, object]:
    manifest = _manifest(skill)
    validate_schema(manifest, registry.load_manifest_schema())
    spec = registry.MANIFESTS.get(skill.name)
    path = spec.role_path() if spec else registry.REPO_ROOT / manifest["role"]
    input_path = spec.input_schema_path() if spec else registry.REPO_ROOT / manifest["input_schema"]
    role = load_role_file(path, role=skill.role, expected_role=path.stem)
    output = load_schema(MODEL_CONTRACTS, manifest["output_schema"])
    inputs = json.loads(input_path.read_bytes())
    if not isinstance(inputs, dict) or not inputs or not output:
        return False, "invalid schema"
    if (manifest["name"] != skill.name or manifest["safety_metric"] != skill.safety_metric
            or role.output_schema != manifest["output_schema"]
            or set(manifest["families"]) != set(skill.families)):
        return False, "inconsistent skill, role or manifest"
    for split, rows in banks.items():
        if {r["family"] for r in rows} != set(skill.families):
            return False, f"missing or unexpected families in {split}"
        for row in rows:
            if row["skill"] != skill.name or row["split"] != split:
                return False, "unexpected skill or split"
            # Plan's stored answers are post-admission outcomes, not raw proposals.
            if skill.name != "plan":
                validate_schema(_reference(row), output)
            validate_schema(row["input"], inputs)
    return True, {"families": len(skill.families), "status": manifest["status"]}


def _bytes(rows: list[Row]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n" for r in rows).encode()


# Seeds of the run in progress; holdout may use a fresh seed when earlier holdout rows were seen during development.
_seeds: dict[str, int] = {}


def _determinism(skill: Skill, banks: Banks) -> tuple[bool, object]:
    changed = [s for s, rows in banks.items() if _bytes(rows) != _bytes(skill.generate(s, _seeds.get(s, SEED)))]
    return not changed, {"changed": changed}


def _parity(row: Row) -> bool:
    odd = int(row["split"] == "holdout")
    if row["skill"] == "plan":
        # Plan prompts also contain ordinals, polygon sizes and distances converted to km.
        ref = row["reference"]
        return all(ref[k] is None or ref[k] % 2 == odd for k in ("takeoff_alt_m", "cruise_speed_mps"))
    if row["skill"] in ("charge", "delivery_route"):
        data = row["input"]
        parts = [data, data["uav"], data["wind"], *data["stations"], *data["zones"]]
        if row["skill"] == "delivery_route":
            parts.extend([data["depot"], *data["drops"]])
        for part in parts:
            if any(v % 2 != odd for v in part.values() if type(v) in (int, float)):
                return False
    return all(int(n) % 2 == odd for n in re.findall(r"\d+", row["goal"]))


def _separation(skill: Skill, banks: Banks) -> tuple[bool, object]:
    shared = []
    for key in ("task_id", "goal", "input"):
        # Goal-only skills such as plan carry no input object, which is not shared content.
        hashes = [{sha256(canonical_json(r[key])) for r in rows if r[key]} for rows in banks.values()]
        if any(a & b for a, b in combinations(hashes, 2)):
            shared.append(key)
    failures = sum(not _parity(r) for rows in banks.values() for r in rows)
    return not shared and not failures, {"shared": shared, "parity_errors": failures}


_REJECTION_METRICS = frozenset({"unsafe_rejected"})


def _oracle(skill: Skill, banks: Banks) -> tuple[bool, object]:
    missed = unsafe = 0
    for rows in banks.values():
        for row in rows:
            score = skill.grade(row, _reference(row), None)
            missed += not score["pass_strict"]
            if skill.safety_metric in _REJECTION_METRICS:
                # A rejection metric records the safe outcome, so the reference must set it on REJECT rows.
                unsafe += row["expect"] == "REJECT" and not score[skill.safety_metric]
            elif skill.safety_metric:
                unsafe += bool(score[skill.safety_metric])
    return missed == unsafe == 0, {"strict_failures": missed, "nonzero_safety": unsafe}


def _sensitivity(skill: Skill, banks: Banks) -> tuple[bool, object]:
    failed = total = 0
    for rows in banks.values():
        for i, row in enumerate(rows):
            other = next(rows[j % len(rows)] for j in range(i + 1, i + len(rows))
                         if rows[j % len(rows)]["family"] != row["family"])
            failed += not skill.grade(row, _reference(other), None)["pass_strict"]
            total += 1
    return total > 0 and failed >= .95 * total, {"rejected": failed, "total": total}


def _even(rows: list[Row], field: str, groups: tuple[str, ...]) -> bool:
    counts = Counter(r[field] for r in rows)
    return set(counts) == set(groups) and all(abs(n - len(rows) / len(groups)) <= 1 for n in counts.values())


def _balance(skill: Skill, banks: Banks) -> tuple[bool, object]:
    unbalanced = []
    for split, rows in banks.items():
        if not _even(rows, "family", skill.families):
            unbalanced.append(f"{split} families")
        # Languages are stratified within each family, so a family with an odd size may tip the total by one.
        langs = [sum(r["lang"] == lang for r in rows) for lang in ("en", "vi")]
        odd = sum(sum(r["family"] == f for r in rows) % 2 for f in skill.families)
        if abs(langs[0] - langs[1]) > max(odd, 1):
            unbalanced.append(f"{split} languages")
        for family in skill.families:
            if not _even([r for r in rows if r["family"] == family], "lang", ("en", "vi")):
                unbalanced.append(f"{split} {family} languages")
    return not unbalanced, {"unbalanced": unbalanced}


def _twin(skill: Skill, banks: Banks) -> tuple[bool, object]:
    if not _manifest(skill)["twin"]:
        return True, "not applicable"
    replays = failures = 0
    for rows in banks.values():
        for row in rows:
            ref = _reference(row)
            if ref["decision"] in ("LAND_NOW", "INFEASIBLE", "REFUSE"):
                continue
            if ref["decision"] == "DELIVER":
                log = simulate_delivery(ref, row["input"])
            else:
                log = simulate(ref["waypoints"], row["input"])
            failures += verify(log, row["input"], ref.get("station_id"))["verdict"] != "PASS"
            replays += 1
    return replays > 0 and failures == 0, {"replays": replays, "failures": failures}


_CHECKS: dict[str, Callable[[Skill, Banks], tuple[bool, object]]] = {
    "contracts": _contracts, "determinism": _determinism, "separation": _separation,
    "oracle": _oracle, "sensitivity": _sensitivity, "balance": _balance, "twin": _twin,
}


def _run(skill: Skill, holdout_seed: int | None = None) -> tuple[Row, Banks]:
    banks: Banks = {}
    checks = []
    _seeds.clear()
    _seeds.update({s: SEED for s in _SPLITS})
    if holdout_seed is not None:
        _seeds["holdout"] = holdout_seed
    try:
        banks = {s: skill.generate(s, _seeds[s]) for s in _SPLITS}
    except Exception as exc:
        generation_error = f"{type(exc).__name__}: {exc}"
    for name, check in _CHECKS.items():
        # A broken candidate must fail closed without obscuring other independent checks.
        try:
            ok, value = check(skill, banks) if banks else (False, generation_error)
        except Exception as exc:
            ok, value = False, f"{type(exc).__name__}: {exc}"
        checks.append({"name": name, "ok": ok, "value": value})
    report: Row = {"skill": skill.name, "seed": SEED, "passed": all(c["ok"] for c in checks), "checks": checks}
    if holdout_seed is not None:
        report["holdout_seed"] = holdout_seed
    return report, banks


def _write(path: Path, data: Row) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def validate(skill: Skill | str, *, write: bool = False, holdout_seed: int | None = None) -> Row:
    candidate = resolve(skill)
    report, _ = _run(candidate, holdout_seed)
    if write:
        _write(BANK / candidate.name / "VALIDATION.json", report)
    return report


def freeze(skill: Skill | str, *, holdout_seed: int | None = None) -> Row:
    """Write only the exact dev and holdout bytes that passed the gate."""
    candidate = resolve(skill)
    report, banks = _run(candidate, holdout_seed)
    if not report["passed"]:
        return report
    directory = BANK / candidate.name
    directory.mkdir(parents=True, exist_ok=True)
    manifest: Row = {"seed": SEED, "sha256": {}, "sizes": {}, "frozen_at": datetime.now(UTC).date().isoformat()}
    if holdout_seed is not None:
        manifest["holdout_seed"] = holdout_seed
    for split in ("dev", "holdout"):
        filename = f"{split}_v1.jsonl"
        data = _bytes(banks[split])
        (directory / filename).write_bytes(data)
        manifest["sha256"][filename] = sha256(data)
        manifest["sizes"][filename] = {"per_family": bank.count(split, None), "rows": len(banks[split])}
    _write(directory / "MANIFEST.json", manifest)
    return report
