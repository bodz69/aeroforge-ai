import shlex
import subprocess
from time import monotonic

import pytest

from aeroforge.infrastructure import ssh_remote_executor
from aeroforge.infrastructure.ssh_remote_executor import SshRemoteExecutor


def test_executor_transfers_contract_and_collects_failed_runner_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("AEROFORGE_SIM_HOST", "fixture-host")
    monkeypatch.setenv("AEROFORGE_SIM_ROOT", "/opt/sim root")
    executor = SshRemoteExecutor()
    calls = []
    heartbeats = []
    deadline = monotonic() + 10

    def command(argv, until, heartbeat):
        assert until == deadline
        calls.append(argv)
        heartbeat()
        return 1 if argv[0] == "ssh" else 0

    monkeypatch.setattr(executor, "_run", command)
    executor.execute(
        tmp_path / "submitted.json", tmp_path / "download", run_id="test-run", token=7,
        deadline=deadline, heartbeat=lambda: heartbeats.append(True),
    )
    upload, ssh, download = calls
    assert upload == [
        "scp", "-o", "BatchMode=yes", "--", str(tmp_path / "submitted.json"),
        "fixture-host:/opt/sim root/runtime/test-run.json",
    ]
    assert ssh[:-1] == ["ssh", "-T", "-o", "BatchMode=yes", "--", "fixture-host"]
    assert shlex.split(ssh[-1]) == [
        "cd", "/opt/sim root/app", "&&", "PYTHONPATH=src", "/opt/sim root/venv/bin/python",
        "-m", "aeroforge.uav_runner", "run", "--contract", "/opt/sim root/runtime/test-run.json",
        "--out", "/opt/sim root/runtime/test-run", "--run-id", "test-run", "--token", "7",
    ]
    assert download == [
        "scp", "-o", "BatchMode=yes", "-r", "--", "fixture-host:/opt/sim root/runtime/test-run",
        str(tmp_path / "download"),
    ]
    assert heartbeats == [True, True, True]


@pytest.mark.parametrize("run_id", ["../escape", "UPPER", "a" * 65, "test\n"])
def test_executor_rejects_invalid_run_ids_before_starting_subprocess(tmp_path, monkeypatch, run_id):
    executor = SshRemoteExecutor()

    def unexpected(*args):
        pytest.fail("Invalid run ID reached subprocess execution")

    monkeypatch.setattr(executor, "_run", unexpected)
    with pytest.raises(ValueError, match="Invalid UAV run ID"):
        executor.execute(
            tmp_path / "submitted.json", tmp_path / "download", run_id=run_id, token=1,
            deadline=monotonic() + 10, heartbeat=lambda: None,
        )


def test_executor_renews_while_waiting_and_kills_timed_out_process(tmp_path, monkeypatch):
    now = 0
    timeouts = []
    heartbeats = []

    class Process:
        def __init__(self, argv, *, stdin, stdout):
            assert argv[0] == "scp"
            assert stdin == stdout == subprocess.DEVNULL
            self.argv = argv
            self.killed = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            assert self.killed

        def wait(self, *, timeout):
            nonlocal now
            now += timeout
            timeouts.append(timeout)
            raise subprocess.TimeoutExpired(self.argv, timeout)

        def poll(self):
            return None

        def kill(self):
            self.killed = True

    monkeypatch.setattr(ssh_remote_executor.subprocess, "Popen", Process)
    monkeypatch.setattr(ssh_remote_executor, "monotonic", lambda: now)
    with pytest.raises(TimeoutError, match="execution deadline"):
        SshRemoteExecutor().execute(
            tmp_path / "submitted.json", tmp_path / "download", run_id="test-run", token=1,
            deadline=7, heartbeat=lambda: heartbeats.append(now),
        )
    assert timeouts == [5, 2]
    assert heartbeats == [0, 5, 7]
