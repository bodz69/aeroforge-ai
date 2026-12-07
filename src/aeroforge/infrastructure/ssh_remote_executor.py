"""Transfer a UAV contract and run it through the simulator host's CLI."""

import os
import re
import shlex
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path, PurePosixPath
from time import monotonic

from aeroforge.application.uav_pipeline import RemoteExecutionError
from aeroforge.domain.uav import SimulatorBusy


class SshRemoteExecutor:
    def __init__(self) -> None:
        self.host = os.environ.get("AEROFORGE_SIM_HOST", "aeroforge-server")
        self.root = PurePosixPath(os.environ.get("AEROFORGE_SIM_ROOT", "/opt/aeroforge"))
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", self.host):
            raise ValueError("AEROFORGE_SIM_HOST must be an SSH host alias")
        if not self.root.is_absolute():
            raise ValueError("AEROFORGE_SIM_ROOT must be an absolute remote path")

    def execute(
        self, contract: Path, evidence_dir: Path, *, run_id: str, token: int,
        deadline: float, heartbeat: Callable[[], None],
    ) -> None:
        if not re.fullmatch(r"[a-z0-9-]{1,64}", run_id):
            raise ValueError("Invalid UAV run ID")

        remote_dir = self.root / "runtime" / run_id
        remote_contract = remote_dir.with_suffix(".json")
        scp = ["scp", "-o", "BatchMode=yes"]
        status = self._run(
            [*scp, "--", str(contract.resolve()), f"{self.host}:{remote_contract}"],
            deadline, heartbeat,
        )
        if status:
            raise RemoteExecutionError(f"Contract upload exited with status {status}")

        runner = shlex.join([
            str(self.root / "venv/bin/python"), "-m", "aeroforge.uav_runner", "run",
            "--contract", str(remote_contract), "--out", str(remote_dir),
            "--run-id", run_id, "--token", str(token),
        ])
        command = f"cd {shlex.quote(str(self.root / 'app'))} && PYTHONPATH=src {runner}"
        status = self._run(
            ["ssh", "-T", "-o", "BatchMode=yes", "--", self.host, command],
            deadline, heartbeat,
        )
        if status == 75:
            raise SimulatorBusy(f"Simulator on {self.host!r} is busy")
        # The runner can publish evidence for incomplete missions before exiting with status 1.
        if status not in (0, 1):
            raise RemoteExecutionError(f"Remote UAV runner exited with status {status}")

        status = self._run(
            [*scp, "-r", "--", f"{self.host}:{remote_dir}", str(evidence_dir.resolve())],
            deadline, heartbeat,
        )
        if status:
            raise RemoteExecutionError(f"Evidence download exited with status {status}")

    @staticmethod
    def _run(argv: Sequence[str], deadline: float, heartbeat: Callable[[], None]) -> int:
        def remaining() -> float:
            budget = deadline - monotonic()
            if budget <= 0:
                raise TimeoutError(f"{argv[0]} exceeded the UAV execution deadline")
            return budget

        heartbeat()
        remaining()
        try:
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        except OSError as exc:
            raise RemoteExecutionError(f"Could not start {argv[0]}: {exc}") from exc
        with process:
            try:
                while True:
                    try:
                        return process.wait(timeout=min(remaining(), 5))
                    except subprocess.TimeoutExpired:
                        heartbeat()
            finally:
                if process.poll() is None:
                    process.kill()
