"""Gateway ordering, denial, and audit behavior with a real SQLite store."""

import hashlib
import json
import os
import subprocess
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from aeroforge.application.tool_gateway import request_digest
from aeroforge.domain.tools import ToolError, ToolRequest
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.sandbox.bwrap import SandboxResult
from aeroforge.infrastructure.sandbox.worktree import Worktrees
from aeroforge.tool_gateway import build_tool_gateway

_POLICY = Path(__file__).resolve().parents[2] / "policies" / "tools.v1.json"
_DIFF = "--- a/main.txt\n+++ b/main.txt\n@@ -1 +1 @@\n-old\n+new\n"


class ToolGatewayTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.db = connect(root / "gateway.sqlite3")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.db.executescript(
            """
            INSERT INTO projects (id) VALUES ('project'), ('other');
            INSERT INTO requirement_versions (id, project_id, sha256) VALUES ('req', 'project', 'hash');
            INSERT INTO tasks (id, project_id, requirement_version_id, idempotency_key)
                VALUES ('task-1', 'project', 'req', 'task-key');
            INSERT INTO project_tool_acl (project_id, role)
                VALUES ('project', 'code'), ('project', 'reviewer'), ('project', 'research'),
                       ('project', 'design');
            """
        )
        self.worktrees = Worktrees(root / "trees")
        self.tree = self.worktrees.root / "task-1"
        self.tree.mkdir()
        (self.tree / "main.txt").write_text("old\n")
        (root / "secret").write_text("outside")
        (self.tree / "escape").symlink_to(root / "secret")
        (self.tree / "loop").symlink_to("loop")
        (self.tree / "internal").symlink_to("main.txt")
        os.mkfifo(self.tree / "fifo")
        self.gateway = build_tool_gateway(self.db, self.worktrees)
        self.request = ToolRequest("repo.read", {"path": "main.txt"}, "code", "project", "task-1", "call-1")

    def assertDenied(self, request: ToolRequest, error: ToolError) -> None:
        with patch("aeroforge.infrastructure.sandbox.bwrap.run") as execute:
            result = self.gateway.call(request)
        execute.assert_not_called()
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, error)
        self.assertEqual(
            self.db.execute(
                "SELECT outcome, policy_sha256, requested_task_id FROM audit_events WHERE id = ?",
                (result.audit_id,),
            ).fetchone(),
            (error, hashlib.sha256(_POLICY.read_bytes()).hexdigest(), request.task_id),
        )

    def approve(self, request: ToolRequest, expiry: datetime) -> None:
        digest = request_digest(request, self.gateway.policy_sha256)
        self.db.execute(
            "INSERT OR REPLACE INTO approvals VALUES (?, ?, ?, ?, ?)",
            (request.project_id, request.task_id, request.tool, digest, expiry.isoformat()),
        )

    def test_path_traversal_variants(self) -> None:
        for path in (
            "../secret", "/etc/passwd", "escape", "loop", "fifo", "dir/../main.txt", "bad\x00name",
            "%2e%2e/secret", "%252e%252e%252fsecret", "%2Fetc/passwd", "%00x", r"C:\secret",
            ".git/config", "%2egit",
        ):
            with self.subTest(path=path):
                self.assertDenied(replace(self.request, args={"path": path}), ToolError.PATH_ESCAPE)

    def test_patch_path_is_checked_before_approval(self) -> None:
        for path in ("../secret", "/outside", "escape", "internal", "%2e%2e/secret", ".git"):
            with self.subTest(path=path):
                self.assertDenied(replace(
                    self.request, tool="repo.patch",
                    args={"diff": f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n"},
                ), ToolError.PATH_ESCAPE)

    def test_role_schema_and_unknown_tool(self) -> None:
        request = replace(self.request, role="reviewer", tool="repo.patch", args={"diff": _DIFF})
        self.assertDenied(request, ToolError.ROLE_DENIED)
        self.assertDenied(replace(request, args={}), ToolError.SCHEMA_INVALID)
        self.assertDenied(replace(request, tool="shell"), ToolError.UNKNOWN_TOOL)
        self.assertDenied(replace(self.request, args={"path": 42}), ToolError.SCHEMA_INVALID)
        self.assertDenied(replace(self.request, tool="test.run", args={"argv": []}), ToolError.SCHEMA_INVALID)

    def test_project_acl_before_path_validation(self) -> None:
        for fields in ({"project_id": "other"}, {"task_id": "missing"}, {"role": "planner"}):
            self.assertDenied(
                replace(self.request, args={"path": "../secret"}, **fields),
                ToolError.ACL_DENIED,
            )

    def test_expired_approval_and_request_binding(self) -> None:
        request = replace(self.request, tool="repo.patch", args={"diff": _DIFF})
        self.assertDenied(request, ToolError.APPROVAL_REQUIRED)
        self.approve(request, datetime.now(UTC) - timedelta(minutes=1))
        self.assertDenied(request, ToolError.APPROVAL_EXPIRED)
        self.approve(request, datetime.now(UTC) + timedelta(minutes=1))
        self.assertDenied(
            replace(request, args={"diff": _DIFF.replace("+new", "+different")}),
            ToolError.APPROVAL_REQUIRED,
        )
        with patch(
            "aeroforge.infrastructure.sandbox.bwrap.run", return_value=SandboxResult(0, "", False, False),
        ) as execute:
            result = self.gateway.call(request)
            self.assertTrue(result.ok)
            self.assertEqual(execute.call_count, 2)
            check, apply = execute.call_args_list
            self.assertEqual(check.args[0][-1], "--check")
            self.assertTrue(check.kwargs["readonly"])
            self.assertFalse(apply.kwargs["readonly"])
            self.assertEqual(check.kwargs["stdin"], apply.kwargs["stdin"])
        self.approve(request, datetime.now(UTC) - timedelta(minutes=1))
        self.assertDenied(request, ToolError.APPROVAL_EXPIRED)

    def test_quota_and_idempotent_replay(self) -> None:
        policy = json.loads(_POLICY.read_bytes())
        policy["tools"]["repo.read"]["quota"]["calls_per_task"] = 1
        policy_file = self.worktrees.root.parent / "test-policy.json"
        policy_file.write_text(json.dumps(policy))
        gateway = build_tool_gateway(self.db, self.worktrees, policy=policy_file)
        request = replace(self.request, args={"path": "internal"})
        with patch(
            "aeroforge.infrastructure.sandbox.bwrap.run",
            return_value=SandboxResult(0, "old\n", False, False),
        ) as execute:
            first = gateway.call(request)
            replay = gateway.call(request)
            blocked = gateway.call(replace(request, idempotency_key="call-2"))
            collision = gateway.call(replace(request, args={"path": "main.txt"}))
            execute.assert_called_once()
            self.assertEqual(execute.call_args.args[0][-1], "/work/main.txt")
        self.assertTrue(first.ok)
        self.assertEqual(replay.output, "old\n")
        self.assertNotEqual(first.audit_id, replay.audit_id)
        self.assertEqual(blocked.error_code, ToolError.QUOTA_EXCEEDED)
        self.assertEqual(collision.error_code, ToolError.SCHEMA_INVALID)
        self.assertEqual(
            self.db.execute("SELECT outcome, policy_sha256 FROM audit_events ORDER BY id").fetchall(),
            [(outcome, gateway.policy_sha256) for outcome in (
                "OK", "OK", ToolError.QUOTA_EXCEEDED, ToolError.SCHEMA_INVALID,
            )],
        )

    def test_execution_exception_and_audit_before_effect(self) -> None:
        def broken(*args: object, **kwargs: object) -> SandboxResult:
            # A separate connection sees the audit row before the effect starts.
            with closing(connect(self.worktrees.root.parent / "gateway.sqlite3")) as db:
                self.assertEqual(db.execute("SELECT outcome FROM audit_events").fetchone(), ("PENDING",))
            raise OSError("execution failed")

        with patch("aeroforge.infrastructure.sandbox.bwrap.run", side_effect=broken) as execute:
            result = self.gateway.call(self.request)
            replay = self.gateway.call(self.request)
        execute.assert_called_once()
        self.assertEqual(result.error_code, ToolError.SANDBOX_ERROR)
        self.assertEqual(replay.error_code, ToolError.SANDBOX_ERROR)
        self.assertEqual(self.db.execute("SELECT outcome FROM audit_events ORDER BY id").fetchall(),
                         [(ToolError.SANDBOX_ERROR,), (ToolError.SANDBOX_ERROR,)])

    def test_knowledge_setup_failure_is_denied(self) -> None:
        with patch(
            "aeroforge.infrastructure.sandbox.bwrap.run",
            return_value=SandboxResult(1, "Failed to create namespace", False, False),
        ):
            request = replace(self.request, tool="knowledge.search", args={"query": "x"}, role="research")
            self.assertEqual(self.gateway.call(request).error_code, ToolError.SANDBOX_ERROR)

    def test_artifact_read_stays_in_artifact_subtree(self) -> None:
        artifacts = self.tree / "artifacts"
        artifacts.mkdir()
        (artifacts / "alias").symlink_to("../main.txt")
        request = replace(self.request, role="design", tool="artifact.read", args={"path": "alias"})
        self.assertDenied(request, ToolError.PATH_ESCAPE)

    def test_downgrade_preserves_transition_audit(self) -> None:
        self.db.execute(
            "INSERT INTO audit_events (task_id, from_state, to_state, actor) VALUES (?, ?, ?, ?)",
            ("task-1", "READY", "LEASED", "worker"),
        )
        self.assertDenied(replace(self.request, tool="unknown"), ToolError.UNKNOWN_TOOL)
        migrate(self.db, target_version=6)
        self.assertEqual(
            self.db.execute("SELECT task_id, from_state, to_state, actor FROM audit_events").fetchall(),
            [("task-1", "READY", "LEASED", "worker")],
        )
        self.assertIsNone(self.db.execute("SELECT name FROM sqlite_master WHERE name = 'approvals'").fetchone())


def test_provision_task_worktree(tmp_path: Path) -> None:
    repo = tmp_path / "base"
    repo.mkdir()
    git = ["/usr/bin/git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    (repo / "file").write_text("base\n")
    subprocess.run([*git, "add", "file"], check=True)
    subprocess.run(
        [*git, "-c", "user.email=m8@example.invalid", "-c", "user.name=M8", "commit", "-qm", "base"],
        check=True,
    )
    tree = Worktrees(tmp_path / "trees").create(repo, "task-123")
    assert subprocess.check_output(["/usr/bin/git", "-C", str(tree), "branch", "--show-current"]) == b"af/task-123\n"
    (tree / "file").write_text("changed\n")
    assert (repo / "file").read_text() == "base\n"
