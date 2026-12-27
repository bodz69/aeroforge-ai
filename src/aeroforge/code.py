"""Run a frozen code change in an isolated Git worktree and review its evidence."""

import argparse
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from aeroforge.application.artifacts import ArtifactRevision, ArtifactService
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.application.orchestrator import Orchestrator
from aeroforge.application.role_profiles import TOOL_POLICY, RoleProfiles
from aeroforge.application.role_runner import RoleRunner
from aeroforge.application.tasks import TaskKind, TaskService
from aeroforge.application.tool_gateway import ToolGateway
from aeroforge.domain.artifact import ArtifactManifest
from aeroforge.domain.tools import ToolRequest, ToolSpec
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate, write_transaction
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.db.tools import SqliteToolStore
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.infrastructure.sandbox.worktree import Worktrees


def _acceptance_criteria(markdown: str) -> list[str]:
    in_acceptance = False
    criteria = []
    for line in markdown.splitlines():
        if re.match(r"^ {0,3}#{1,2}(?:[ \t]+|$)", line):
            in_acceptance = bool(re.fullmatch(r" {0,3}##[ \t]+Acceptance(?:[ \t]+#+)?[ \t]*", line))
        elif in_acceptance and (bullet := re.fullmatch(r" {0,3}[-*+][ \t]+(\S.*)", line)):
            criteria.append(bullet[1].strip())
    if not criteria:
        raise ValueError("The requirement must have a ## Acceptance section with a bullet list")
    return criteria


class _CodeWorktrees(Worktrees):
    def __init__(self, root: Path, repo: Path, base: str) -> None:
        super().__init__(root)
        self.repo = repo
        self.base = base
        self.producer_task: str | None = None
        self.created: set[str] = set()

    @contextmanager
    def prepare(self, request: ToolRequest, spec: ToolSpec) -> Iterator[Callable[[], str]]:
        if request.role == TaskKind.CODE:
            self.producer_task = request.task_id
        if request.role == TaskKind.REVIEWER and self.producer_task is not None:
            # Authorization and auditing use the reviewer's task. Reads use the candidate tree.
            request = replace(request, task_id=self.producer_task)
        if request.task_id not in self.created:
            self.create(self.repo, request.task_id, self.base)
            self.created.add(request.task_id)
        with super().prepare(request, spec) as execute:
            yield execute


class _CodeArtifacts(ArtifactService):
    def __init__(self, db: sqlite3.Connection, cas: FileSystemCAS, versions: dict[str, str]) -> None:
        super().__init__(SqliteArtifactRepository(db), cas)
        self.versions = versions

    def create_revision(
        self, content: bytes | str | os.PathLike[str], manifest: ArtifactManifest, *,
        project_id: str, logical_name: str,
    ) -> ArtifactRevision:
        manifest = replace(manifest, tool_versions={**manifest.tool_versions, **self.versions})
        self.cas.put(manifest.canonical_json())
        return super().create_revision(content, manifest, project_id=project_id, logical_name=logical_name)


def _version(executable: str) -> str:
    try:
        return subprocess.check_output(
            [executable, "--version"], text=True, stderr=subprocess.DEVNULL, timeout=5,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def run(
    data_dir: Path, repo: Path, requirement: Path, test_cmd: str,
    producer_profile: str, reviewer_profile: str, *,
    registry_path: Path = MODEL_CONTRACTS / "registry.json",
) -> dict[str, object]:
    markdown = requirement.read_bytes().decode("utf-8")
    criteria = _acceptance_criteria(markdown)
    test_argv = shlex.split(test_cmd)
    if not 1 <= len(test_argv) <= 64 or any(not arg or len(arg) > 4096 or "\x00" in arg for arg in test_argv):
        raise ValueError("--test-cmd must contain 1 to 64 nonempty arguments of at most 4096 characters")

    registry = ModelRegistry.load(registry_path)
    for profile in (producer_profile, reviewer_profile):
        if profile not in registry.entries:
            raise ValueError(f"Unknown model profile: {profile}")
    repo = Path(subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--show-toplevel"], text=True, timeout=10,
    ).removesuffix("\n")).resolve()
    base = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--verify", "HEAD^{commit}"], text=True, timeout=10,
    ).strip()

    data_dir = data_dir.resolve()
    cas = FileSystemCAS(data_dir)
    digest = cas.put(json.dumps({
        "workflow": "code_change", "markdown": markdown, "acceptance_criteria": criteria,
        "base_commit": base, "test_argv": test_argv,
    }, sort_keys=True, ensure_ascii=False).encode()).name
    project_id = f"code-{uuid4().hex}"
    requirement_id = f"{project_id}-requirement"
    with closing(connect(data_dir / "code.sqlite3")) as db:
        migrate(db)
        with write_transaction(db):
            db.execute("INSERT INTO projects (id) VALUES (?)", (project_id,))
            db.execute(
                "INSERT INTO requirement_versions (id, project_id, frozen, sha256) VALUES (?, ?, 1, ?)",
                (requirement_id, project_id, digest),
            )
            db.executemany(
                "INSERT INTO project_tool_acl (project_id, role) VALUES (?, ?)",
                [(project_id, role) for role in (TaskKind.PLANNER, TaskKind.CODE, TaskKind.REVIEWER)],
            )

        tool_gateway = ToolGateway(SqliteToolStore(db), _CodeWorktrees(data_dir / "worktrees", repo, base), TOOL_POLICY)
        gateway = Gateway(registry, {"ollama": OllamaProvider()}, SqliteModelTraces(db).write)
        roles = RoleRunner(gateway, tool_gateway, RoleProfiles.load(), max_invalid_outputs=2)
        result = Orchestrator(
            TaskService(SqliteTaskRepository(db)), roles,
            _CodeArtifacts(db, cas, {"git": _version("git"), "bwrap": _version("bwrap")}), cas,
            model_profile=producer_profile, reviewer_model_profile=reviewer_profile, test_argv=test_argv,
        ).run(requirement_id)
        (attempts,) = db.execute(
            "SELECT COUNT(*) FROM model_traces JOIN tasks ON tasks.id = model_traces.task_id WHERE project_id = ?",
            (project_id,),
        ).fetchone()

    evidence = result.test_evidence
    if evidence is not None:
        for outcome in (evidence.patch, evidence.test):
            if outcome is not None and not outcome.ok:
                print(f"{outcome.error_code}: {outcome.output or ''}".rstrip(), file=sys.stderr)
    if result.reason:
        print(result.reason, file=sys.stderr)
    return {
        "task_id": result.task_ids[1] if len(result.task_ids) > 1 else result.task_ids[0],
        "verdict": result.status,
        "tests_passed": evidence is not None and evidence.passed,
        "reviewer_verdict": result.reviewer_verdict,
        "patch_sha256": result.artifact.content_sha256 if result.artifact else None,
        "attempts": attempts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser("run", help="Run a code change and report model attempts and verdict as JSON")
    command.add_argument("--data-dir", required=True, type=Path)
    command.add_argument("--repo", required=True, type=Path)
    command.add_argument("--requirement", required=True, type=Path)
    command.add_argument("--test-cmd", required=True, help="Test command parsed as argv without a shell")
    command.add_argument("--producer-profile", default="precise_qwen35")
    command.add_argument("--reviewer-profile", default="precise_qwen35_think")
    command.add_argument("--registry", type=Path, default=MODEL_CONTRACTS / "registry.json")
    args = parser.parse_args()
    try:
        result = run(
            args.data_dir, args.repo, args.requirement, args.test_cmd, args.producer_profile,
            args.reviewer_profile, registry_path=args.registry,
        )
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
