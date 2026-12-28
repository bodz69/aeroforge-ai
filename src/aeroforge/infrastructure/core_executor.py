"""Run a leased AeroForge Core flight in a network-disabled child process."""

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from aeroforge.application.uav_pipeline import RemoteExecutionError
from aeroforge.domain.core_release import ROOT


class CoreExecutor:
    host = "aeroforge.sim6"

    def execute(
        self,
        contract: Path,
        evidence_dir: Path,
        *,
        run_id: str,
        token: int,
        deadline: float,
        heartbeat: Callable[[], None],
        limit_s: int | None = None,
    ) -> None:
        args = [
            sys.executable,
            "-B",
            "-S",
            "-P",
            "-m",
            "aeroforge.core_runner_v3" if json.loads(contract.read_bytes()).get("policy_ref", {}).get("id") == "uav.v3" else "aeroforge.core_runner",
            "run",
            "--contract",
            str(contract.resolve()),
            "--out",
            str(evidence_dir.resolve()),
            "--run-id",
            run_id,
            "--token",
            str(token),
        ]
        if limit_s is not None:
            args.extend(["--limit-s", str(limit_s)])
        heartbeat()
        if monotonic() >= deadline:
            raise TimeoutError("Core launch deadline expired")
        with subprocess.Popen(
            args,
            cwd=ROOT,
            env={"PYTHONPATH": str(ROOT / "src"), "PYTHONPYCACHEPREFIX": str(evidence_dir.resolve() / ".unused")},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        ) as child:
            try:
                while True:
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise TimeoutError("Core execution deadline expired")
                    try:
                        child.wait(timeout=min(1.0, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        heartbeat()
                heartbeat()
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
        try:
            manifest = json.loads((evidence_dir / "manifest.json").read_bytes())
            if (
                manifest["fencing_token"] != token
                or manifest["run_id"] != run_id
                or manifest["status"] != "FINALIZED"
            ):
                raise ValueError("Wrong simulator lease or incomplete output")
        except (OSError, KeyError, ValueError, TypeError) as exc:
            raise RemoteExecutionError(f"Core exited {child.returncode}: {exc}") from exc
