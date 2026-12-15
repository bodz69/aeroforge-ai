"""Manifest-driven discovery and registry for UAV skills."""

import importlib
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import validate
from aeroforge.application.role_profiles import RoleProfile, load_role_file
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.skills.base import Skill

type SkillStatus = Literal["DRAFT", "VALIDATED", "BASELINED", "ACTIVE", "RETIRED"]

REPO_ROOT = MODEL_CONTRACTS.parents[1]
SKILLS_DIR = MODEL_CONTRACTS.parent / "skills"
MANIFEST_SCHEMA_PATH = SKILLS_DIR / "SkillManifest.v1.json"

ACTIVE_STATUSES: frozenset[SkillStatus] = frozenset({"ACTIVE"})
RESEARCH_STATUSES: frozenset[SkillStatus] = frozenset({"VALIDATED", "BASELINED", "ACTIVE"})
DOMAIN_ORDER: tuple[str, ...] = ("planning", "safety", "diagnostics", "maths", "delivery")

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class SkillManifest:
    name: str
    version: int
    domain: str
    title_vi: str
    title_en: str
    description_vi: str
    module: str
    role: str
    output_schema: str
    input_schema: str
    families: tuple[str, ...]
    safety_metric: str | None
    status: SkillStatus
    protocol: str | None = None
    twin: bool = False
    requires_text: bool = False
    description_en: str | None = None
    family_titles_vi: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    ui: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    root: Path = REPO_ROOT

    def _resolve(self, raw: str) -> Path:
        path = Path(raw)
        if path.is_absolute():
            return path
        candidate = self.root / path
        return candidate if candidate.exists() else REPO_ROOT / path

    def role_path(self) -> Path:
        return self._resolve(self.role)

    def input_schema_path(self) -> Path:
        return self._resolve(self.input_schema)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "domain": self.domain,
            "title_vi": self.title_vi,
            "title_en": self.title_en,
            "description_vi": self.description_vi,
            "module": self.module,
            "role": self.role,
            "output_schema": self.output_schema,
            "input_schema": self.input_schema,
            "families": list(self.families),
            "safety_metric": self.safety_metric,
            "status": self.status,
            "protocol": self.protocol,
            "twin": self.twin,
            "ui": dict(self.ui),
        }


def _domain_rank(domain: str) -> tuple[int, str]:
    try:
        return DOMAIN_ORDER.index(domain), domain
    except ValueError:
        return len(DOMAIN_ORDER), domain


def load_manifest_schema(path: Path = MANIFEST_SCHEMA_PATH) -> dict[str, Any]:
    raw = json.loads(path.read_bytes())
    if not isinstance(raw, dict):
        raise ValueError(f"Skill manifest schema {path} must be a JSON object")
    return raw


def load_manifest(
    path: Path,
    *,
    schema: Mapping[str, Any] | None = None,
    root: Path | None = None,
) -> SkillManifest:
    """Parse and validate a single skill manifest JSON file."""
    manifest_schema = schema if schema is not None else load_manifest_schema()
    try:
        data = json.loads(path.read_bytes())
        validate(data, dict(manifest_schema))
    except (OSError, ValueError, InvalidStructuredOutput) as exc:
        raise ValueError(f"Invalid skill manifest {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Invalid skill manifest {path}: expected JSON object")
    if data["name"] != path.stem:
        raise ValueError(f"Skill manifest {path} name {data['name']!r} does not match filename {path.stem!r}")
    base_root = root if root is not None else (REPO_ROOT if path.resolve().is_relative_to(REPO_ROOT) else path.parent)
    return SkillManifest(
        name=str(data["name"]),
        version=int(data["version"]),
        domain=str(data["domain"]),
        title_vi=str(data["title_vi"]),
        title_en=str(data["title_en"]),
        description_vi=str(data["description_vi"]),
        module=str(data["module"]),
        role=str(data["role"]),
        output_schema=str(data["output_schema"]),
        input_schema=str(data["input_schema"]),
        families=tuple(data["families"]),
        safety_metric=data["safety_metric"],
        status=cast(SkillStatus, data["status"]),
        protocol=data.get("protocol"),
        twin=bool(data.get("twin", False)),
        requires_text=bool(data.get("requires_text", False)),
        description_en=data.get("description_en"),
        family_titles_vi=MappingProxyType(dict(data.get("family_titles_vi") or {})),
        ui=MappingProxyType(dict(data.get("ui") or {})),
        root=base_root,
    )


def discover(
    *directories: Path,
    schema_path: Path = MANIFEST_SCHEMA_PATH,
    root: Path | None = None,
) -> tuple[dict[str, Skill], dict[str, SkillManifest]]:
    """Discover skill manifests in the given directories and import each skill's SKILL."""
    dirs = directories or (SKILLS_DIR,)
    schema = load_manifest_schema(schema_path)
    loaded: list[tuple[SkillManifest, Skill]] = []
    seen: set[str] = set()
    for directory in dirs:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            if path.name == MANIFEST_SCHEMA_PATH.name:
                continue
            item = load_manifest(path, schema=schema, root=root)
            if item.name in seen:
                raise ValueError(f"Duplicate skill manifest for {item.name!r}")
            try:
                module = importlib.import_module(item.module)
            except Exception as exc:
                _LOG.warning("Skipping skill manifest %s: failed to import %s (%s)", path, item.module, exc)
                continue
            skill = getattr(module, "SKILL", None)
            if not isinstance(skill, Skill):
                _LOG.warning("Skipping skill manifest %s: module %s does not expose SKILL", path, item.module)
                continue
            if skill.name != item.name:
                _LOG.warning(
                    "Skipping skill manifest %s: SKILL.name %r does not match manifest name %r",
                    path, skill.name, item.name,
                )
                continue
            seen.add(item.name)
            loaded.append((item, skill))
    loaded.sort(key=lambda pair: (_domain_rank(pair[0].domain), pair[0].name))
    skills = {item.name: skill for item, skill in loaded}
    manifests_map = {item.name: item for item, _ in loaded}
    return skills, manifests_map


SKILLS: dict[str, Skill] = {}
MANIFESTS: dict[str, SkillManifest] = {}


def reload(
    *directories: Path,
    schema_path: Path = MANIFEST_SCHEMA_PATH,
    root: Path | None = None,
) -> dict[str, Skill]:
    """Reload SKILLS and MANIFESTS in place from the given manifest directories."""
    skills, manifests_map = discover(*directories, schema_path=schema_path, root=root)
    SKILLS.clear()
    SKILLS.update(skills)
    MANIFESTS.clear()
    MANIFESTS.update(manifests_map)
    return SKILLS


def get(name: str) -> Skill:
    try:
        return SKILLS[name]
    except KeyError:
        raise ValueError(f"Unknown UAV skill: {name}") from None


def manifest(name: str) -> SkillManifest:
    try:
        return MANIFESTS[name]
    except KeyError:
        raise ValueError(f"Unknown UAV skill: {name}") from None


def manifests() -> dict[str, SkillManifest]:
    return dict(MANIFESTS)


def by_status(*statuses: SkillStatus) -> dict[str, Skill]:
    allowed = set(statuses)
    return {name: skill for name, skill in SKILLS.items() if MANIFESTS[name].status in allowed}


def active() -> dict[str, Skill]:
    """Skills eligible for curriculum practice and human requests (ACTIVE only)."""
    return {name: skill for name, skill in SKILLS.items() if MANIFESTS[name].status in ACTIVE_STATUSES}


def research_eligible() -> dict[str, Skill]:
    """Skills eligible for the research CLI (VALIDATED, BASELINED, ACTIVE)."""
    return {name: skill for name, skill in SKILLS.items() if MANIFESTS[name].status in RESEARCH_STATUSES}


def role_for(name: str, *, schema_dir: Path = MODEL_CONTRACTS) -> RoleProfile:
    """Load the role profile declared in the skill's manifest."""
    spec = get(name)
    item = manifest(name)
    return load_role_file(item.role_path(), role=spec.role, schema_dir=schema_dir)


reload()
