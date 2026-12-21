"""Host-only checks for actual Bubblewrap confinement."""

import os
import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from aeroforge.domain.tools import ToolQuota, ToolRequest, ToolSpec
from aeroforge.infrastructure.sandbox.bwrap import SandboxResult, bwrap_usable, run
from aeroforge.infrastructure.sandbox.worktree import Worktrees


@unittest.skipUnless(bwrap_usable(), "Bubblewrap namespaces are unavailable")
class BubblewrapTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.worktrees = Worktrees(Path(directory.name) / "trees")
        self.tree = self.worktrees.root / "task-1"
        self.tree.mkdir()

    def sandbox(self, argv: list[str], *, timeout: float = 5, output: int = 4096) -> SandboxResult:
        return run(argv, self.tree, timeout, 256, 10, output)

    def python(self, code: str) -> str:
        result = self.sandbox(["/usr/bin/python3", "-c", code])
        self.assertEqual(result.returncode, 0, result.output)
        return result.output

    def test_network_connect_fails(self) -> None:
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            result = self.python(f"""
import socket
try:
    socket.create_connection(("127.0.0.1", {server.getsockname()[1]}), timeout=1)
except OSError:
    print("blocked")
""")
        self.assertEqual(result, "blocked\n")

    def test_cannot_read_home_or_ssh(self) -> None:
        home = self.worktrees.root.parent / "host-home"
        (home / ".ssh").mkdir(parents=True)
        (home / ".ssh" / "key").write_text("host-only")
        (home / "private").write_text("host-only")
        with patch.dict(os.environ, {"HOME": str(home)}):
            self.python(f"""
from pathlib import Path
import os
assert "HOME" not in os.environ
assert not Path({str(home / "private")!r}).exists()
assert not Path({str(home / ".ssh" / "key")!r}).exists()
assert not Path({str(Path.home() / ".ssh")!r}).exists()
""")

    def test_worktree_is_only_writable_persistent_mount(self) -> None:
        outside = self.worktrees.root / "outside"
        self.python(f"""
from pathlib import Path
for name in ("/other", "/etc/escaped", "/usr/escaped", {str(outside)!r}):
    try:
        Path(name).write_text("blocked")
    except OSError:
        pass
    else:
        raise AssertionError(name)
Path("/tmp/scratch").write_text("ephemeral")
Path("/work/allowed").write_text("inside")
""")
        self.assertEqual((self.tree / "allowed").read_text(), "inside")
        self.assertFalse(outside.exists())

    def test_fork_fanout_hits_process_limit(self) -> None:
        output = self.python("""
import errno
import os
import signal
children = []
try:
    for _ in range(160):
        try:
            pid = os.fork()
        except OSError as exc:
            assert exc.errno == errno.EAGAIN
            print("limited")
            break
        if pid == 0:
            signal.pause()
            os._exit(0)
        children.append(pid)
finally:
    for pid in children:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
""")
        self.assertEqual(output, "limited\n")

    def test_wall_timeout_kills_infinite_loop(self) -> None:
        result = self.sandbox(["/bin/sh", "-c", "echo started; while :; do :; done"], timeout=1)
        self.assertTrue(result.timed_out)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.output, "started\n")

    def test_environment_contains_no_secrets(self) -> None:
        with patch.dict(os.environ, {
            "SSH_AUTH_SOCK": "/tmp/ssh-agent", "DOCKER_HOST": "unix:///var/run/docker.sock",
            "AWS_SECRET_ACCESS_KEY": "test-secret", "HOME": "/host",
        }):
            result = self.sandbox(["/usr/bin/env"])
        self.assertEqual(result.returncode, 0, result.output)
        env = dict(line.split("=", 1) for line in result.output.splitlines())
        self.assertEqual(env, {"PATH": "/usr/bin:/bin", "PWD": "/work"})

    def test_output_is_truncated(self) -> None:
        result = self.sandbox(["/usr/bin/python3", "-c", "print('x' * 100000)"], output=40)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.truncated)
        self.assertEqual(result.output, "x" * 40)

    def test_patch_check_then_apply_and_readonly_tests(self) -> None:
        (self.tree / "file").write_text("base\n")
        quota = ToolQuota(1, 5, 256, 3, 4096)
        request = ToolRequest("repo.patch", {
            "diff": "--- a/file\n+++ b/file\n@@ -1 +1 @@\n-base\n+updated\n",
        }, "code", "project", "task-1", "patch")
        with self.worktrees.prepare(request, ToolSpec(request.tool, {}, frozenset({"code"}), True, quota)) as execute:
            execute()
        self.assertEqual((self.tree / "file").read_text(), "updated\n")
        request = ToolRequest("test.run", {
            "argv": ["/bin/sh", "-c", "echo replacement > /work/file"],
        }, "reviewer", "project", "task-1", "test")
        with self.worktrees.prepare(request, ToolSpec(request.tool, {}, frozenset({"reviewer"}), False, quota)) as execute:
            with self.assertRaises(RuntimeError):
                execute()
        self.assertEqual((self.tree / "file").read_text(), "updated\n")


def test_custom_bwrap_and_extra_ro_paths_are_validated(tmp_path, monkeypatch):
    import pytest

    from aeroforge.infrastructure.sandbox import bwrap as sandbox

    monkeypatch.setenv("AEROFORGE_BWRAP", "relative/bwrap")
    with pytest.raises(PermissionError):
        sandbox._bwrap()
    monkeypatch.delenv("AEROFORGE_BWRAP")
    for bad in ("relative/dir", "/", str(tmp_path / "missing"), "/tmp", f"{tmp_path}/../x"):
        monkeypatch.setenv("AEROFORGE_SANDBOX_RO_PATHS", bad)
        with pytest.raises(ValueError):
            sandbox._extra_ro_paths()
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("AEROFORGE_SANDBOX_RO_PATHS", f"{runtime}:")
    assert sandbox._extra_ro_paths() == (str(runtime.resolve()),)


def test_extra_ro_path_is_visible_and_read_only(tmp_path, monkeypatch):
    import pytest

    from aeroforge.infrastructure.sandbox import bwrap as sandbox

    if not sandbox.bwrap_usable():
        pytest.skip("bubblewrap namespaces unavailable")
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "marker").write_text("ok")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setenv("AEROFORGE_SANDBOX_RO_PATHS", str(runtime))
    shown = sandbox.run(["/bin/cat", str(runtime / "marker")], work, 5, 128, 2, 1024)
    assert shown.returncode == 0 and shown.output.strip() == "ok"
    written = sandbox.run(["/bin/sh", "-c", f"echo x > {runtime}/marker"], work, 5, 128, 2, 1024)
    assert written.returncode != 0 and (runtime / "marker").read_text() == "ok"
