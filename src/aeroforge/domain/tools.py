"""Typed requests, results, and policy for tool execution."""

from dataclasses import dataclass
from enum import StrEnum


class ToolError(StrEnum):
    SCHEMA_INVALID = "SCHEMA_INVALID"
    ROLE_DENIED = "ROLE_DENIED"
    ACL_DENIED = "ACL_DENIED"
    PATH_ESCAPE = "PATH_ESCAPE"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVAL_EXPIRED = "APPROVAL_EXPIRED"
    SANDBOX_ERROR = "SANDBOX_ERROR"
    UNKNOWN_TOOL = "UNKNOWN_TOOL"


@dataclass(frozen=True, slots=True)
class ToolQuota:
    calls_per_task: int
    timeout_s: int
    mem_mb: int
    cpu_s: int
    max_output_bytes: int


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    input_schema: dict[str, object]
    roles: frozenset[str]
    needs_approval: bool
    quota: ToolQuota


@dataclass(frozen=True, slots=True)
class ToolRequest:
    tool: str
    args: dict[str, object]
    role: str
    project_id: str
    task_id: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class ToolResult:
    ok: bool
    output: str | None
    error_code: ToolError | None
    audit_id: int | None


class PathEscape(ValueError):
    """A requested path is unsafe for the bound worktree."""
