import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from aeroforge import code
from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.domain.model import ModelResponse, ModelUsage
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.infrastructure.sandbox import bwrap

_ROOT = Path(__file__).resolve().parents[2]
_PLAN = json.dumps({"summary": "plan reasoning", "steps": [
    {"action": "Implement clamp", "verification": "Run the six tests"},
]})
_PATCH = """--- a/clamp.py\t
+++ b/clamp.py\t
@@ -1,2 +1,4 @@
 def clamp(value, lower, upper):
-    return value
+    if lower > upper:
+        raise ValueError("inverted bounds")
+    return min(upper, max(lower, value))
"""
_CONTENT = """def clamp(value, lower, upper):
    if lower > upper:
        raise ValueError("inverted bounds")
    return min(upper, max(lower, value))
"""


def _proposal(content=_CONTENT, path="clamp.py"):
    return json.dumps({"rationale": "producer reasoning", "edits": [{"path": path, "new_content": content}]})


_APPROVAL = '{"verdict":"APPROVE","findings":[]}'
_TEST_CMD = "python3 -m pytest -q tests"


def _tool(name, args):
    return ModelResponse("", None, [
        {"function": {"name": name, "arguments": args}},
    ], ModelUsage(), 0, ModelRegistry.load().entries["coder_primary"].revision)


@pytest.fixture
def example(tmp_path, monkeypatch):
    repo = tmp_path / "clamp repo"
    subprocess.run([_ROOT / "scripts/make_example_repo.sh", repo], check=True, timeout=10)
    data = tmp_path / "data"
    monkeypatch.setattr(sys, "argv", [
        "aeroforge.code", "run", "--data-dir", str(data), "--repo", str(repo),
        "--requirement", str(repo / "requirement.md"), "--test-cmd", _TEST_CMD,
        "--producer-profile", "coder_primary", "--reviewer-profile", "reviewer_qwen35",
        "--registry", str(MODEL_CONTRACTS / "registry.json"),
    ])

    # On hosts without namespaces, only substitute process launching. The actual worktree
    # adapter must still check the patch and issue a read-only test invocation.
    if not bwrap.bwrap_usable():
        def launch(argv, worktree, timeout_s, mem_mb, cpu_s, max_output_bytes, *, stdin=b"", readonly=False):
            if list(argv) == _TEST_CMD.split():
                assert readonly
                argv = [sys.executable, *argv[1:], "-p", "no:cacheprovider"]
            elif Path(argv[0]).name in {"cat", "ls", "find"}:
                assert readonly
                target = 1 if Path(argv[0]).name == "find" else -1
                argv = list(argv)
                argv[target] = str(worktree / Path(argv[target]).relative_to("/work"))
            else:
                assert "apply" in argv
            process = subprocess.run(
                argv, cwd=worktree, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=timeout_s,
            )
            output = process.stdout[:max_output_bytes].decode(errors="replace")
            return bwrap.SandboxResult(process.returncode, output, False, len(process.stdout) > max_output_bytes)

        monkeypatch.setattr(bwrap, "run", launch)
    return repo, data


@pytest.mark.parametrize(("content", "verdict"), [
    (_CONTENT, "PASS"),
    (_CONTENT.replace("min(upper, max(lower, value))", "value"), "FAIL"),
], ids=["pass", "failed-tests"])
def test_code_workflow(example, monkeypatch, capsys, content, verdict):
    repo, data = example
    provider = FakeProvider([
        _PLAN,
        _proposal(content),
        _tool("repo.read", {"path": "clamp.py"}),
        _APPROVAL,
    ])
    monkeypatch.setattr(code, "OllamaProvider", lambda: provider)

    assert code.main() == (0 if verdict == "PASS" else 1)
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert set(result) == {"task_id", "verdict", "tests_passed", "reviewer_verdict", "patch_sha256", "attempts"}
    assert result["verdict"] == verdict
    assert result["reviewer_verdict"] == "APPROVE"
    assert result["tests_passed"] == (verdict == "PASS")
    assert result["attempts"] == 4
    assert (repo / "clamp.py").read_text() == "def clamp(value, lower, upper):\n    return value\n"

    _, producer, reviewer, reviewer_final = provider.calls
    assert producer.model_profile == "coder_primary"
    assert reviewer.model_profile == "reviewer_qwen35"
    assert reviewer.trace.task_id != producer.trace.task_id == result["task_id"]
    assert len(reviewer.messages) == 2
    assert "plan reasoning" not in str(reviewer.messages)
    assert "producer reasoning" not in str(reviewer.messages)
    read_result = json.loads(reviewer_final.messages[-1]["content"])["data"]
    assert read_result["ok"]
    assert read_result["output"] == content
    files = [json.loads(message["content"]) for message in producer.messages[2:]]
    assert {entry["data"]["path"]: entry["data"]["content"] for entry in files}["clamp.py"] == (
        repo / "clamp.py"
    ).read_text()

    with closing(sqlite3.connect(data / "code.sqlite3")) as db:
        patch_calls = db.execute(
            "SELECT outcome FROM audit_events WHERE tool = 'repo.write_files' ORDER BY id",
        ).fetchall()
        assert patch_calls == [("OK",)]
        tests_run = db.execute("SELECT COUNT(*) FROM audit_events WHERE tool = 'test.run'").fetchone()[0]
        assert tests_run == 1
        if verdict == "PASS":
            manifest_sha, state = db.execute(
                "SELECT manifest_sha256, status FROM artifact_revisions WHERE content_sha256 = ?",
                (result["patch_sha256"],),
            ).fetchone()
            assert state == "FINALIZED"
            cas = FileSystemCAS(data)
            assert cas.get(result["patch_sha256"]).decode() == _PATCH
            manifest = json.loads(cas.get(manifest_sha))
            assert manifest["model_revision"] == ModelRegistry.load().entries["coder_primary"].revision
            assert manifest["producer_task"] == result["task_id"]
            assert set(manifest["tool_versions"]) >= {"tool_policy", "git", "bwrap"}
            (requirement_sha,) = manifest["input_artifact_hashes"]
            assert db.execute(
                "SELECT frozen, sha256 FROM requirement_versions",
            ).fetchone() == (1, requirement_sha)
            requirement = json.loads(cas.get(requirement_sha))
            assert requirement["markdown"] == (repo / "requirement.md").read_text()
            assert len(requirement["acceptance_criteria"]) == 5
            assert requirement["test_argv"] == _TEST_CMD.split()
            assert requirement["base_commit"] == subprocess.check_output(
                ["git", "-C", repo, "rev-parse", "HEAD"], text=True,
            ).strip()


def test_invalid_json_twice_moves_code_task_to_retry_wait(example, monkeypatch, capsys):
    _, data = example
    provider = FakeProvider([_PLAN, "not JSON", "{broken"])
    monkeypatch.setattr(code, "OllamaProvider", lambda: provider)

    assert code.main() == 1
    result = json.loads(capsys.readouterr().out)
    assert result == {
        "task_id": provider.calls[-1].trace.task_id,
        "verdict": "RETRY_WAIT",
        "tests_passed": False,
        "reviewer_verdict": None,
        "patch_sha256": None,
        "attempts": 3,
    }
    with closing(sqlite3.connect(data / "code.sqlite3")) as db:
        assert db.execute("SELECT state FROM tasks WHERE id = ?", (result["task_id"],)).fetchone() == ("RETRY_WAIT",)
        assert db.execute("SELECT COUNT(*) FROM audit_events WHERE tool IN ('repo.write_files', 'test.run')").fetchone() == (0,)


def test_failed_apply_stderr_reaches_next_proposal(example, monkeypatch, capsys):
    _, data = example
    launch = bwrap.run
    check_count = 0

    def fail_first_check(argv, *args, **kwargs):
        nonlocal check_count
        if "apply" in argv and "--check" in argv:
            check_count += 1
            if check_count == 1:
                kwargs["stdin"] = b"invalid patch\n"
        return launch(argv, *args, **kwargs)

    monkeypatch.setattr(bwrap, "run", fail_first_check)
    provider = FakeProvider([_PLAN, _proposal(), _proposal(), _APPROVAL])
    monkeypatch.setattr(code, "OllamaProvider", lambda: provider)

    assert code.main() == 0
    result = json.loads(capsys.readouterr().out)
    feedback = provider.calls[2].messages[-1]
    assert feedback["role"] == "tool"
    assert feedback["tool_name"] == "repo.write_files"
    error = json.loads(feedback["content"])["data"]
    assert error["error_code"] == "SANDBOX_ERROR"
    assert "No valid patches in input" in error["output"]
    assert 0 < len(error["output"].encode()) <= 2048
    assert result["tests_passed"]
    assert check_count == 2
    with closing(sqlite3.connect(data / "code.sqlite3")) as db:
        assert db.execute(
            "SELECT outcome FROM audit_events WHERE tool = 'repo.write_files' ORDER BY id",
        ).fetchall() == [("SANDBOX_ERROR",), ("OK",)]
