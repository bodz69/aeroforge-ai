"""Run a bounded subprocess in a Bubblewrap namespace."""

import os
import resource
import selectors
import signal
import subprocess
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_BWRAP = "/usr/bin/bwrap"
_SYSTEMD_RUN = "/usr/bin/systemd-run"
_SYSTEMD_RUN = "/usr/bin/systemd-run"
_SYSTEM_PATHS = ("/usr", "/lib", "/lib64", "/bin", "/etc/alternatives")
_NPROC = 128
_FILE_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class SandboxResult:
    returncode: int
    output: str
    timed_out: bool
    truncated: bool


def _limits(mem_mb: int, cpu_s: int) -> None:
    for kind, limit in (
        (resource.RLIMIT_AS, mem_mb * 1024 * 1024),
        (resource.RLIMIT_CPU, cpu_s),
        (resource.RLIMIT_FSIZE, _FILE_BYTES),
        (resource.RLIMIT_CORE, 0),
    ):
        _, hard_limit = resource.getrlimit(kind)
        if hard_limit != resource.RLIM_INFINITY:
            limit = min(limit, hard_limit)
        resource.setrlimit(kind, (limit, limit))


def _kill_group(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _collect(
    process: subprocess.Popen[bytes], deadline: float, max_bytes: int,
) -> SandboxResult:
    assert process.stdout is not None
    output = bytearray()
    truncated = False
    timed_out = False
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise subprocess.TimeoutExpired(process.args, 0)
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    selector.unregister(process.stdout)
                    break
                available = max_bytes - len(output)
                truncated |= len(chunk) > available
                output.extend(chunk[:available])
        process.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        if process.returncode is None:
            _kill_group(process)
            process.wait()
    return SandboxResult(process.returncode, output.decode("utf-8", "replace"), timed_out, truncated)


def run(
    argv: Sequence[str], worktree: Path, timeout_s: float, mem_mb: int, cpu_s: int,
    max_output_bytes: int, *, stdin: bytes = b"", readonly: bool = False,
) -> SandboxResult:
    """Mount just the runtime and task worktree, with bounded output and execution."""
    if not argv or min(timeout_s, mem_mb, cpu_s, max_output_bytes) <= 0:
        raise ValueError("Sandbox command and limits must be nonempty and positive")
    if os.getuid() == 0:
        raise PermissionError("Sandbox must run from an unprivileged account")
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime_dir or not Path(_SYSTEMD_RUN).exists():
        raise PermissionError("Sandbox requires a systemd user session for cgroup limits")
    worktree = worktree.resolve(strict=True)
    if not worktree.is_dir() or worktree == Path("/"):
        raise ValueError("Invalid sandbox worktree")

    # Process and memory caps use a transient cgroup scope: RLIMIT_NPROC counts every
    # process of the host user and makes namespace creation fail with EAGAIN.
    command = [
        _SYSTEMD_RUN, "--user", "--scope", "--quiet", "--collect",
        "-p", f"TasksMax={_NPROC}", "-p", f"MemoryMax={mem_mb}M", "-p", "MemorySwapMax=0", "--",
        _BWRAP, "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent",
        "--uid", "65534", "--gid", "65534", "--cap-drop", "ALL",
        "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
    ]
    for path in _SYSTEM_PATHS:
        if Path(path).exists():
            command.extend(("--ro-bind", path, path))
    command.extend((
        "--ro-bind" if readonly else "--bind", str(worktree), "/work",
        "--size", str(_FILE_BYTES), "--tmpfs", "/tmp",
        "--proc", "/proc", "--dev", "/dev", "--remount-ro", "/", "--chdir", "/work",
        "--", *argv,
    ))
    with tempfile.TemporaryFile() as input_file:
        input_file.write(stdin)
        input_file.seek(0)
        deadline = time.monotonic() + timeout_s
        with subprocess.Popen(
            command, stdin=input_file, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env={"XDG_RUNTIME_DIR": runtime_dir, "PATH": "/usr/bin:/bin"},
            start_new_session=True, preexec_fn=lambda: _limits(mem_mb, cpu_s),
        ) as process:
            return _collect(process, deadline, max_output_bytes)


def bwrap_usable() -> bool:
    """Probe the actual isolation configuration used by the sandbox."""
    try:
        with tempfile.TemporaryDirectory() as directory:
            result = run(["/usr/bin/true"], Path(directory), 3, 128, 2, 1024)
            return result.returncode == 0 and not result.timed_out
    except (OSError, subprocess.SubprocessError):
        return False
