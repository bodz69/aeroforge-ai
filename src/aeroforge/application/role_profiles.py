"""Load role profiles against the tool policy and model contracts."""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import load_schema, validate
from aeroforge.application.tasks import TaskKind
from aeroforge.domain.model import InvalidStructuredOutput, ModelBudget

ROLE_CONTRACTS = MODEL_CONTRACTS.parent / "roles"
TOOL_POLICY = MODEL_CONTRACTS.parents[1] / "policies" / "tools.v1.json"

_STRING = {"type": "string", "minLength": 1}
_POSITIVE_INT = {"type": "integer", "minimum": 1}
_NONNEGATIVE_INT = {"type": "integer", "minimum": 0}


def _object(optional: Mapping[str, object] = MappingProxyType({}), **properties: object) -> dict[str, object]:
    return {
        "type": "object", "properties": {**properties, **optional}, "required": list(properties),
        "additionalProperties": False,
    }


_PROFILE_SCHEMA = _object(
    optional={"view": {"type": "string", "enum": ["columns", "unicode"]}},
    role=_STRING,
    instruction=_STRING,
    context_policy=_object(
        max_retrieved_chunks=_NONNEGATIVE_INT, include_requirement={"type": "boolean"},
    ),
    output_schema=_STRING,
    tool_allowlist={"type": "array", "items": _STRING},
    budget=_object(
        max_input_tokens=_POSITIVE_INT, max_output_tokens=_POSITIVE_INT,
        deadline_s=_POSITIVE_INT, max_model_calls=_POSITIVE_INT, max_tool_calls=_NONNEGATIVE_INT,
    ),
    evaluator_id=_STRING,
)


def schema_prompt(directory: Path, name: str) -> str:
    """Tell the model its answer format. Constrained decoding enforces the schema, but does not show it to the model."""
    schema = json.dumps(load_schema(directory, name), ensure_ascii=False, separators=(",", ":"))
    return f"Reply with exactly one JSON object that matches this JSON Schema, and nothing else: {schema}"


@dataclass(frozen=True)
class ContextPolicy:
    max_retrieved_chunks: int
    include_requirement: bool


@dataclass(frozen=True)
class RoleProfile:
    role: TaskKind
    instruction: str
    context_policy: ContextPolicy
    output_schema: str
    tool_allowlist: tuple[str, ...]
    model_budget: ModelBudget
    max_model_calls: int
    max_tool_calls: int
    evaluator_id: str
    # "columns" shows every log in the user message column by column (skills/telemetry.py). "unicode" is for plan, whose
    # goal otherwise reaches the model with every Vietnamese letter as an escape such as \u1edb.
    view: str | None = None


def _parse_profile(
    path: Path,
    *,
    role: TaskKind,
    schema_dir: Path,
    expected_role: str | None = None,
    permitted_tools: object = (),
    known_tools: set[str] | None = None,
) -> RoleProfile:
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
        validate(profile, _PROFILE_SCHEMA)
        allowlist = tuple(profile["tool_allowlist"])
        if expected_role is not None and profile["role"] != expected_role:
            raise ValueError("Role or tool allowlist is outside policy")
        if known_tools is None:
            if allowlist:
                raise ValueError("Dynamic skill and open roles must not request tools")
        else:
            if (
                type(permitted_tools) is not list
                or len(set(allowlist)) != len(allowlist)
                or set(allowlist) - set(permitted_tools)
                or set(allowlist) - known_tools
                or (role is TaskKind.REVIEWER and {"repo.patch", "repo.write_files"}.intersection(allowlist))
            ):
                raise ValueError("Role or tool allowlist is outside policy")
        budget = profile["budget"]
        context = profile["context_policy"]
        if any(
            type(value) is not int or value < (0 if name == "max_tool_calls" else 1)
            for name, value in budget.items()
        ) or (
            type(context["max_retrieved_chunks"]) is not int
            or context["max_retrieved_chunks"] < 0
        ):
            raise ValueError("Budgets and chunk counts are outside their permitted ranges")
        if role is TaskKind.REVIEWER and not context["include_requirement"]:
            raise ValueError("Reviewer requires the frozen requirement")
        load_schema(schema_dir, profile["output_schema"])
        return RoleProfile(
            role, profile["instruction"], ContextPolicy(**context),
            profile["output_schema"], allowlist,
            ModelBudget(budget["max_input_tokens"], budget["max_output_tokens"], budget["deadline_s"]),
            budget["max_model_calls"], budget["max_tool_calls"], profile["evaluator_id"], profile.get("view"),
        )
    except (OSError, InvalidStructuredOutput, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid role profile {path}: {exc}") from exc


def load_role_file(
    path: Path,
    *,
    role: TaskKind = TaskKind.UAV_SKILL,
    expected_role: str | None = None,
    schema_dir: Path = MODEL_CONTRACTS,
) -> RoleProfile:
    """Load a tool-free role profile directly from a manifest or contract path."""
    return _parse_profile(path, role=role, schema_dir=schema_dir, expected_role=expected_role)


def load_named_role(
    name: str,
    directory: Path = ROLE_CONTRACTS,
    *,
    role: TaskKind = TaskKind.UAV_SKILL,
    schema_dir: Path = MODEL_CONTRACTS,
) -> RoleProfile:
    """Load a tool-free named role contract (such as uav_router or uav_open)."""
    if not name or Path(name).name != name:
        raise ValueError(f"Invalid role name {name!r}")
    return load_role_file(directory / f"{name}.json", role=role, expected_role=name, schema_dir=schema_dir)


@dataclass(frozen=True)
class RoleProfiles:
    entries: Mapping[TaskKind, RoleProfile]
    policy_sha256: str

    @classmethod
    def load(
        cls, directory: Path = ROLE_CONTRACTS, *, policy: Path = TOOL_POLICY,
        schema_dir: Path = MODEL_CONTRACTS,
    ) -> "RoleProfiles":
        raw = policy.read_bytes()
        tool_policy = json.loads(raw)
        if tool_policy.get("version") != 1:
            raise ValueError("Unsupported tool policy version")
        known_tools = set(tool_policy["tools"].keys())
        entries: dict[TaskKind, RoleProfile] = {}
        for role in TaskKind:
            if role is TaskKind.UAV_SKILL:
                continue
            path = directory / f"{role}.json"
            try:
                permitted = tool_policy["roles"][role]
            except KeyError as exc:
                raise ValueError(f"Invalid role profile {path}: {exc}") from exc
            entries[role] = _parse_profile(
                path, role=role, schema_dir=schema_dir, expected_role=role.value,
                permitted_tools=permitted, known_tools=known_tools,
            )
        return cls(MappingProxyType(entries), hashlib.sha256(raw).hexdigest())
