"""Provision task worktrees and execute worktree-scoped tools."""

import fcntl
import re
import stat
import subprocess
from difflib import unified_diff
from io import StringIO
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from typing import cast
from urllib.parse import unquote

from aeroforge.domain.tools import PathEscape, ToolRequest, ToolSpec
from aeroforge.infrastructure.sandbox import bwrap

_TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_HUNK = re.compile(r"@@ -[0-9]+(?:,([0-9]+))? \+[0-9]+(?:,([0-9]+))? @@.*")
_PATCH_INDEX = re.compile(r"index [0-9a-f]+\.\.[0-9a-f]+(?: 100(?:644|755))?")
_PATCH_FILE_MODE = re.compile(r"(new|deleted) file mode 100(?:644|755)")


def _check_path_text(path: str) -> None:
    # Check URL spellings at every layer, but use the supplied filename on disk.
    while True:
        if (
            not path or len(path) > 4096 or "\x00" in path or "\\" in path or Path(path).is_absolute()
            or PureWindowsPath(path).drive
            or any(part.casefold() in {"..", ".git"} for part in path.split("/"))
        ):
            raise PathEscape("Unsafe worktree path")
        decoded = unquote(path)
        if decoded == path:
            return
        path = decoded


def contained_path(root: Path, path: str, *, follow_symlinks: bool = True) -> Path:
    """Return a resolved worktree-relative path through safe filesystem entries."""
    _check_path_text(path)
    root = root.resolve(strict=True)
    pending = deque(Path(path).parts)
    current = root
    symlinks = 0
    while pending:
        part = pending.popleft()
        if part == "..":
            if current == root:
                raise PathEscape("Symlink leaves the worktree")
            current = current.parent
            continue
        _check_path_text(part)
        entry = current / part
        try:
            mode = entry.lstat().st_mode
        except FileNotFoundError:
            current = entry
            continue
        except (OSError, ValueError) as exc:
            raise PathEscape("Cannot resolve worktree path") from exc
        if stat.S_ISLNK(mode):
            if not follow_symlinks:
                raise PathEscape("Symlinks are unavailable for this tool path")
            symlinks += 1
            if symlinks > 40:
                raise PathEscape("Too many symlinks")
            target = entry.readlink()
            if target.is_absolute():
                try:
                    target = target.relative_to(root)
                except ValueError as exc:
                    raise PathEscape("Symlink leaves the worktree") from exc
                current = root
            pending.extendleft(reversed(target.parts))
        elif stat.S_ISDIR(mode) or stat.S_ISREG(mode):
            current = entry
        else:
            raise PathEscape("Special files are unavailable")
    return current.relative_to(root)


def _patch_path(header: str, prefix: str) -> str | None:
    if not header.startswith(prefix):
        raise ValueError("Expected a unified diff header")
    name = header[len(prefix):].split("\t", 1)[0]
    return None if name == "/dev/null" else name


def _copy_hunks(lines: list[str], index: int, patch: list[str]) -> int:
    start = index
    while index < len(lines) and (match := _HUNK.fullmatch(lines[index])):
        before, after = (int(count) if count is not None else 1 for count in match.groups())
        patch.append(lines[index])
        index += 1
        while before or after:
            if index == len(lines):
                raise ValueError("Incomplete unified diff hunk")
            line = lines[index]
            if line.startswith((" ", "-")):
                before -= 1
            if line.startswith((" ", "+")):
                after -= 1
            if before < 0 or after < 0 or not line.startswith((" ", "+", "-")):
                raise ValueError("Invalid unified diff hunk")
            patch.append(line)
            index += 1
            if index < len(lines) and lines[index] == r"\ No newline at end of file":
                patch.append(lines[index])
                index += 1
    if index == start:
        raise ValueError("Expected a unified diff hunk")
    return index


def _checked_patch(root: Path, diff: str) -> bytes:
    """Validate text hunks and pass Git only the checked file headers and hunks."""
    lines = diff.removesuffix("\n").split("\n")
    patch: list[str] = []
    index = 0
    while index < len(lines):
        git_header = None
        file_mode = None
        if lines[index].startswith("diff --git "):
            git_header = lines[index]
            index += 1
            if index < len(lines) and _PATCH_FILE_MODE.fullmatch(lines[index]):
                file_mode = lines[index]
                index += 1
            if index < len(lines) and _PATCH_INDEX.fullmatch(lines[index]):
                index += 1
        if index + 1 >= len(lines):
            raise ValueError("Incomplete unified diff")
        old = _patch_path(lines[index], "--- ")
        new = _patch_path(lines[index + 1], "+++ ")
        if (old is None or old.startswith("a/")) and (new is None or new.startswith("b/")):
            old = old[2:] if old is not None else None
            new = new[2:] if new is not None else None
        for path in (old, new):
            if path is not None:
                if path == "." or any(ord(character) < 32 for character in path) or path.startswith('"'):
                    raise PathEscape("Unsafe unified diff path")
                target = contained_path(root, path, follow_symlinks=False)
                if (root / target).is_dir():
                    raise PathEscape("Patch paths must be regular files")
        path = new if new is not None else old
        if path is None or (old is not None and new is not None and old != new):
            raise ValueError("Expected a file add, delete, or text change")
        if git_header is not None and git_header != f"diff --git a/{path} b/{path}":
            raise PathEscape("Unexpected Git diff path")
        if file_mode is not None:
            if git_header is None or (file_mode.startswith("new") and old is not None) or (
                file_mode.startswith("deleted") and new is not None
            ):
                raise ValueError("File mode does not match the unified diff")
            patch.extend((git_header, file_mode))
        patch.extend((
            "--- /dev/null" if old is None else f"--- a/{old}\t",
            "+++ /dev/null" if new is None else f"+++ b/{new}\t",
        ))
        index = _copy_hunks(lines, index + 2, patch)
    return ("\n".join(patch) + "\n").encode("utf-8")


def _write_targets(root: Path, edits: list[dict[str, str]]) -> dict[Path, str]:
    targets: dict[Path, str] = {}
    for edit in edits:
        name = edit["path"]
        if any(ord(character) < 32 for character in name):
            raise PathEscape("Unsafe edit path")
        path = contained_path(root, name, follow_symlinks=False)
        if (root / path).is_dir():
            raise PathEscape("Edit paths must be regular files")
        if path in targets:
            raise ValueError(f"Duplicate edit path: {path}")
        if "\0" in edit["new_content"]:
            raise ValueError(f"Edit contents must be text: {path}")
        targets[path] = edit["new_content"]
    if any(parent in targets for path in targets for parent in path.parents):
        raise ValueError("An edit path cannot be a parent directory of another edit")
    return targets


def _file_diff(root: Path, path: Path, new: str) -> Iterator[str]:
    try:
        old = (root / path).read_bytes().decode("utf-8")
    except FileNotFoundError:
        old = None
    if old == new:
        return
    if old is not None and "\0" in old:
        raise ValueError(f"Existing file must be text: {path}")
    if old is None:
        yield f"diff --git a/{path} b/{path}\n"
        yield "new file mode 100644\n"
    for line in unified_diff(
        StringIO(old or "", newline="\n").readlines(), StringIO(new, newline="\n").readlines(),
        "/dev/null" if old is None else f"a/{path}\t", f"b/{path}\t",
    ):
        if line.endswith("\n"):
            yield line
        else:
            yield line + "\n\\ No newline at end of file\n"


class Worktrees:
    """Manage worktrees under a trusted directory, separate from the base repository."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._locks = self.root / ".locks"
        self._locks.mkdir(mode=0o700, exist_ok=True)

    @staticmethod
    def _check_task(task_id: str) -> None:
        if not _TASK_ID.fullmatch(task_id):
            raise PathEscape("Invalid task ID for a worktree")

    @contextmanager
    def _lock(self, task_id: str) -> Iterator[Path]:
        self._check_task(task_id)
        with (self._locks / task_id).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield self.root / task_id

    def create(self, base_repo: Path, task_id: str, base: str = "HEAD") -> Path:
        with self._lock(task_id) as path:
            if path.exists() or path.is_symlink():
                raise FileExistsError(path)
            command = [
                "/usr/bin/git", "-C", str(base_repo.resolve(strict=True)),
                "-c", "core.hooksPath=/dev/null",
            ]
            options = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1"}
            revision = subprocess.run(
                [*command, "rev-parse", "--verify", "--end-of-options", base + "^{commit}"],
                env=options, check=True, capture_output=True, timeout=15,
            ).stdout.decode("ascii").strip()
            subprocess.run(
                [*command, "worktree", "add", "-b", f"af/{task_id}", str(path), revision],
                env=options, check=True, capture_output=True, timeout=30,
            )
            return path

    @contextmanager
    def prepare(self, request: ToolRequest, spec: ToolSpec) -> Iterator[Callable[[], str]]:
        # Serialize validation and execution against other tools on this task.
        with self._lock(request.task_id) as root:
            if root.is_symlink():
                raise PathEscape("Invalid task worktree")
            if not root.is_dir():
                raise FileNotFoundError("Task worktree has not been provisioned")
            match request.tool:
                case "repo.read" | "artifact.read" | "repo.list":
                    requested = str(request.args.get("path", "."))
                    if request.tool == "artifact.read":
                        _check_path_text(requested)
                        artifacts = contained_path(root, "artifacts", follow_symlinks=False)
                        path = artifacts / contained_path(root / artifacts, requested)
                    else:
                        path = contained_path(root, requested)
                    target = str(Path("/work") / path)
                    if request.tool == "repo.list" and request.args.get("recursive"):
                        argv = [
                            "/usr/bin/find", target, "-iname", ".git", "-prune", "-o",
                            "-type", "f", "-printf", r"%P\0",
                        ]
                    elif request.tool == "repo.list":
                        argv = ["/usr/bin/ls", "-1", "--", target]
                    else:
                        argv = ["/usr/bin/cat", "--", target]
                    limit = request.args.get("max_bytes")
                    max_bytes = int(cast(int, limit)) if limit is not None else None
                    yield lambda: self._run(root, spec, argv, readonly=True, max_bytes=max_bytes)
                case "repo.patch":
                    patch = _checked_patch(root, str(request.args["diff"]))
                    yield lambda: self._apply_patch(root, spec, patch)
                case "repo.write_files":
                    targets = _write_targets(root, cast(list[dict[str, str]], request.args["edits"]))
                    yield lambda: self._write_files(root, spec, targets)
                case "test.run":
                    commands = request.args["argv"]
                    if not isinstance(commands, list) or any("\x00" in arg for arg in commands):
                        raise ValueError("Invalid test command")
                    yield lambda: self._run(root, spec, commands, readonly=True)
                case "knowledge.search":
                    path = contained_path(root, "knowledge", follow_symlinks=False)
                    argv = [
                        "/bin/sh", "-c", '/usr/bin/grep -r -n -I -F -e "$1" -- "$2"; [ "$?" -le 1 ]',
                        "knowledge.search", str(request.args["query"]), str(Path("/work") / path),
                    ]
                    yield lambda: self._run(root, spec, argv, readonly=True)
                case _:
                    raise ValueError("Tool has no sandbox handler")

    @staticmethod
    def _run(
        root: Path, spec: ToolSpec, argv: list[str], *, readonly: bool,
        stdin: bytes = b"", max_bytes: int | None = None,
    ) -> str:
        quota = spec.quota
        result = bwrap.run(
            argv, root, quota.timeout_s, quota.mem_mb, quota.cpu_s, max_bytes or quota.max_output_bytes,
            stdin=stdin, readonly=readonly,
        )
        if result.timed_out or result.returncode != 0:
            fallback = "Sandbox command timed out" if result.timed_out else f"Command exited with {result.returncode}"
            raise RuntimeError(result.output.strip() or fallback)
        if max_bytes is not None and result.truncated:
            raise ValueError(f"File exceeds the {max_bytes}-byte context limit")
        return result.output

    def _write_files(self, root: Path, spec: ToolSpec, targets: dict[Path, str]) -> str:
        patch = "".join(line for path in sorted(targets) for line in _file_diff(root, path, targets[path]))
        if not patch:
            raise ValueError("The proposed contents make no changes")
        self._apply_patch(root, spec, patch.encode("utf-8"))
        return patch

    def _apply_patch(self, root: Path, spec: ToolSpec, patch: bytes) -> str:
        # Git must never interpret the linked worktree's checkout-controlled metadata.
        argv = ["/usr/bin/git", "--git-dir=/dev/null", "apply", "-p1"]
        self._run(root, spec, [*argv, "--check"], readonly=True, stdin=patch)
        return self._run(root, spec, argv, readonly=False, stdin=patch)
