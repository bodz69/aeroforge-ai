"""Content inventory shared by the release tool and the offline runner."""

import hashlib
import json
from pathlib import Path
from typing import Any

from aeroforge.domain.uav import canonical_contract_json

ROOT = Path(__file__).resolve().parents[3]
RELEASE = ROOT / "contracts/core/release.v1.json"
POLICY = ROOT / "policies/uav.v2.json"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def inventory(root: Path = ROOT) -> list[dict[str, str]]:
    package = root / "src/aeroforge"
    core = package / "core"
    sources = [core / name for name in ("__init__.py", "vehicle.py", "params.py")]
    for folder in (core / "fc", core / "sim6", package / "core_runner"):
        sources.extend(folder.rglob("*.py"))
    sources.extend((root / "contracts/core").rglob("*.json"))
    sources.extend([root / "contracts/link/aerolink.v1.json", root / "contracts/uav/experiment.v2.json"])
    sources.extend(
        package / name
        for name in (
            "__init__.py",
            "application/__init__.py",
            "domain/__init__.py",
            "application/model_schema.py",
            "application/core_admission.py",
            "application/uav_admission.py",
            "domain/uav.py",
            "domain/model.py",
            "domain/core_release.py",
        )
    )
    return [
        {"path": p.relative_to(root).as_posix(), "sha256": digest(p.read_bytes())}
        for p in sorted(sources)
        if p.name != "release.v1.json"
    ]


def build(release_id: str) -> dict[str, Any]:
    files = inventory()
    return {"id": release_id, "files": files, "sha256": digest(canonical_contract_json(files))}


def check_release(release_id: str, expected: str) -> None:
    actual = build(release_id)
    if actual != json.loads(RELEASE.read_bytes()) or actual["sha256"] != expected:
        raise ValueError("Installed files differ from the pinned core release")


def pinned_runner_hash() -> str:
    files = json.loads(RELEASE.read_bytes())["files"]
    prefix = "src/aeroforge/core_runner/"
    sources = {f["path"].removeprefix(prefix): f["sha256"] for f in files if f["path"].startswith(prefix)}
    return digest(canonical_contract_json(sources))
