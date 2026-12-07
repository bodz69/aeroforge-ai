"""Authorize and audit typed tool calls before executing their effects."""

import hashlib
import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from aeroforge.application.model_schema import validate
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.domain.tools import PathEscape, ToolError, ToolQuota, ToolRequest, ToolResult, ToolSpec


def _error_output(error: ToolError, detail: str | None) -> str:
    message = (detail or "").strip() or error.value
    return message.encode("utf-8", "replace")[:2048].decode("utf-8", "ignore")


class ToolStore(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def can_access(self, request: ToolRequest) -> bool: ...
    def execution(self, request: ToolRequest) -> tuple[str, str, str | None] | None: ...
    def execution_count(self, request: ToolRequest) -> int: ...
    def approval_expiry(self, request: ToolRequest, request_sha256: str) -> str | None: ...
    def audit(
        self, request: ToolRequest, policy_sha256: str, request_sha256: str | None,
        outcome: str, output: str | None = None, *, reserve: bool = False,
    ) -> int: ...
    def finish(self, audit_id: int, outcome: str, output: str | None) -> None: ...


class ToolExecutor(Protocol):
    def prepare(
        self, request: ToolRequest, spec: ToolSpec,
    ) -> AbstractContextManager[Callable[[], str]]: ...


def request_digest(request: ToolRequest, policy_sha256: str) -> str:
    """Bind approvals and replays to the exact request and policy version."""
    payload = json.dumps(
        [policy_sha256, request.project_id, request.task_id, request.role,
         request.tool, request.idempotency_key, request.args],
        sort_keys=True, separators=(",", ":"), allow_nan=False,
    )
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _load_specs(raw: bytes) -> dict[str, ToolSpec]:
    policy = json.loads(raw)
    if policy["version"] != 1:
        raise ValueError("Unsupported tool policy version")
    roles, tools = policy["roles"], policy["tools"]
    if any(type(names) is not list or set(names) - tools.keys() for names in roles.values()):
        raise ValueError("Invalid role allowlist")
    specs = {}
    for name, entry in tools.items():
        limits = entry["quota"]
        if any(type(value) is not int or value <= 0 for value in limits.values()):
            raise ValueError("Invalid tool quota")
        if type(entry["needs_approval"]) is not bool or not isinstance(entry["input_schema"], dict):
            raise ValueError("Invalid tool policy entry")
        specs[name] = ToolSpec(
            name, entry["input_schema"], frozenset(role for role, names in roles.items() if name in names),
            entry["needs_approval"], ToolQuota(**limits),
        )
    return specs


class ToolGateway:
    def __init__(
        self, store: ToolStore, executor: ToolExecutor, policy: Path,
        *, now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        raw = policy.read_bytes()
        self._specs = _load_specs(raw)
        self.policy_sha256 = hashlib.sha256(raw).hexdigest()
        self._store = store
        self._executor = executor
        self._now = now

    def model_tools(self, role: str, allowlist: tuple[str, ...]) -> list[dict[str, object]]:
        """Describe the intersection of the profile and the active tool policy."""
        return [
            {"type": "function", "function": {
                "name": name, "parameters": json.loads(json.dumps(self._specs[name].input_schema)),
            }}
            for name in allowlist
            if name in self._specs and role in self._specs[name].roles
        ]

    def call(
        self, request: ToolRequest, *, allowlist: tuple[str, ...] | None = None,
    ) -> ToolResult:
        digest = None
        audit_id = None
        try:
            spec = self._specs.get(request.tool) if isinstance(request.tool, str) else None
            if spec is None:
                return self._record(request, ToolError.UNKNOWN_TOOL)
            try:
                validate(request.args, spec.input_schema)
                validate(
                    [request.role, request.project_id, request.task_id, request.idempotency_key],
                    {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 512}},
                )
                request = replace(request, args=json.loads(json.dumps(request.args, allow_nan=False)))
                digest = request_digest(request, self.policy_sha256)
            except (InvalidStructuredOutput, ValueError, TypeError, RecursionError) as exc:
                return self._record(request, ToolError.SCHEMA_INVALID, output=str(exc))
            if request.role not in spec.roles or (allowlist is not None and request.tool not in allowlist):
                return self._record(request, ToolError.ROLE_DENIED, digest)
            if not self._store.can_access(request):
                return self._record(request, ToolError.ACL_DENIED, digest)
            try:
                with self._executor.prepare(request, spec) as execute:
                    with self._store.transaction():
                        prior = self._store.execution(request)
                        if prior is not None and prior[0] != digest:
                            return self._record(request, ToolError.SCHEMA_INVALID, digest)
                        if prior is None and self._store.execution_count(request) >= spec.quota.calls_per_task:
                            return self._record(request, ToolError.QUOTA_EXCEEDED, digest)
                        if spec.needs_approval:
                            expiry = self._store.approval_expiry(request, digest)
                            if expiry is None:
                                return self._record(request, ToolError.APPROVAL_REQUIRED, digest)
                            expires_at = datetime.fromisoformat(expiry)
                            # SQLite's CURRENT_TIMESTAMP and timezone-free values are UTC.
                            if expires_at.tzinfo is None:
                                expires_at = expires_at.replace(tzinfo=UTC)
                            if expires_at <= self._now():
                                return self._record(request, ToolError.APPROVAL_EXPIRED, digest)
                        if prior is not None:
                            _, outcome, output = prior
                            error = None if outcome == "OK" else ToolError.SANDBOX_ERROR
                            return self._record(request, error, digest, output)
                        reserved_id = self._store.audit(
                            request, self.policy_sha256, digest, "PENDING", reserve=True,
                        )
                    audit_id = reserved_id
                    output = execute()
                    self._store.finish(audit_id, "OK", output)
            except PathEscape as exc:
                if audit_id is None:
                    return self._record(request, ToolError.PATH_ESCAPE, digest, str(exc))
                raise
            return ToolResult(True, output, None, audit_id)
        except Exception as exc:
            error = ToolError.SANDBOX_ERROR
            output = _error_output(error, str(exc))
            try:
                if audit_id is None:
                    return self._record(request, error, digest, output)
                self._store.finish(audit_id, error, output)
            except Exception:
                # A failed audit store cannot authorize execution.
                pass
            return ToolResult(False, output, error, audit_id)

    def _record(
        self, request: ToolRequest, error: ToolError | None, digest: str | None = None,
        output: str | None = None,
    ) -> ToolResult:
        if error is not None:
            output = _error_output(error, output)
        audit_id = self._store.audit(request, self.policy_sha256, digest, error or "OK", output)
        return ToolResult(error is None, output, error, audit_id)
