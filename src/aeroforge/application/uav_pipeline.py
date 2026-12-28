"""Run a proposed UAV experiment through admission and independent verification."""

import hashlib
import json
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Protocol

from aeroforge.application.artifacts import ArtifactService
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.role_profiles import RoleProfile, RoleProfiles
from aeroforge.application.tasks import TaskDefinition, TaskKind, TaskReason, TaskService
from aeroforge.application.uav_planning import Admission, experiment_run_id as experiment_run_id, plan_mission
from aeroforge.domain.artifact import ArtifactManifest, IntegrityError
from aeroforge.domain.model import BudgetExceeded, ModelTimeout, ProviderError
from aeroforge.domain.task import TaskState
from aeroforge.domain.uav import SimulatorBusy, SimulatorLease, StaleSimulatorLease
from aeroforge.verification import uav_verifier_v2 as uav_verifier

_ACTOR = TaskKind.UAV_EXPERIMENT.value
_LEASE_S = 30


class RemoteExecutionError(RuntimeError):
    """The remote command or evidence transfer could not finish."""


class RemoteExecutor(Protocol):
    def execute(
        self, contract: Path, evidence_dir: Path, *, run_id: str, token: int,
        deadline: float, heartbeat: Callable[[], None],
    ) -> None:
        """Write the evidence directory, calling heartbeat at least every 5 seconds.

        The deadline is monotonic. Abort on timeout or heartbeat failure.
        """
        ...


class SimulatorLeases(Protocol):
    def acquire(self, resource: str, owner: str, container_name: str, lease_s: float) -> SimulatorLease: ...

    def renew(self, lease: SimulatorLease, lease_s: float) -> SimulatorLease: ...

    def release(self, lease: SimulatorLease) -> None: ...


@dataclass(frozen=True)
class UavRunResult:
    task_id: str
    run_id: str
    state: TaskState
    admission: Admission | None
    verdict: uav_verifier.Verdict | None
    artifact_hashes: dict[str, str]
    reason: TaskReason | None = None


class UavPipeline:
    _experiment_id = staticmethod(experiment_run_id)

    def __init__(
        self, tasks: TaskService, gateway: Gateway, artifacts: ArtifactService,
        leases: SimulatorLeases, remote: RemoteExecutor, *, resource: str, role: RoleProfile | None = None,
    ) -> None:
        self.tasks = tasks
        self.gateway = gateway
        self.artifacts = artifacts
        self.leases = leases
        self.remote = remote
        self.resource = resource
        self.role = role or RoleProfiles.load().entries[TaskKind.UAV_EXPERIMENT]

    def run(self, task: TaskDefinition, goal: str, model_profile: str) -> UavRunResult:
        self.tasks.start(task, _ACTOR)
        return self._run(task, goal, model_profile, checkpoint=None)

    def run_attempt(
        self, task: TaskDefinition, goal: str, model_profile: str, checkpoint: Callable[[], None],
        *, fencing_token: int, extra_system: str | None = None,
    ) -> UavRunResult:
        """Execute a leased task. The worker owns its state transitions."""
        return self._run(
            task, goal, model_profile, checkpoint=checkpoint, fencing_token=fencing_token, extra_system=extra_system,
        )

    def _run(
        self, task: TaskDefinition, goal: str, model_profile: str, *, checkpoint: Callable[[], None] | None,
        fencing_token: int | None = None, extra_system: str | None = None,
    ) -> UavRunResult:
        run_id = self._experiment_id(task.id)
        hashes: dict[str, str] = {}
        repair_used = False

        def end(result: UavRunResult, state: TaskState, reason: TaskReason | None = None) -> UavRunResult:
            if checkpoint is None:
                return self._end(result, state, reason)
            checkpoint()
            report = json.dumps({
                "admission": result.admission, "artifact_hashes": hashes, "fencing_token": fencing_token,
                "first_pass_admission": "REJECTED" if repair_used else result.admission,
                "repair_used": repair_used,
                "lessons_sha256": hashlib.sha256(extra_system.encode()).hexdigest() if extra_system else None,
            }).encode()
            self._save(task, "result.json", report, list(hashes.values()))
            return replace(result, state=state, reason=reason)

        def before_repair() -> None:
            nonlocal repair_used
            if checkpoint is not None:
                checkpoint()
            repair_used = True

        if checkpoint is not None:
            checkpoint()
        result = UavRunResult(task.id, run_id, TaskState.RUNNING, None, None, hashes)
        try:
            plan = plan_mission(
                self.gateway, self.role, goal, model_profile, task.id, run_id=run_id, before_repair=before_repair,
                extra_system=extra_system,
            )
        except (BudgetExceeded, ModelTimeout, ProviderError) as exc:
            return end(result, TaskState.RETRY_WAIT, TaskReason("model_error", str(exc)))
        except OSError as exc:
            return end(result, TaskState.FAILED, TaskReason("contract_unavailable", str(exc)))

        result = replace(result, admission=plan.admission)
        if plan.admission == "REJECTED":
            assert plan.rejection_code is not None and plan.rejection_detail is not None
            return end(result, TaskState.FAILED, TaskReason(plan.rejection_code, plan.rejection_detail))
        contract = plan.contract
        assert contract is not None and plan.max_duration_s is not None
        try:
            with TemporaryDirectory(prefix="aeroforge-uav-") as directory:
                work = Path(directory)
                download = work / "download"
                if checkpoint is not None:
                    checkpoint()
                frozen = self.tasks.frozen_requirement(task.requirement_version_id)
                hashes["contract.json"] = self._save(
                    task, "contract.json", contract, [frozen.sha256], model_revision=plan.model_revision,
                )
                contract_path = work / "submitted.json"
                contract_path.write_bytes(contract)
                try:
                    self._execute(contract_path, download, run_id, plan.max_duration_s + 60, checkpoint)
                except SimulatorBusy as exc:
                    return end(result, TaskState.RETRY_WAIT, TaskReason("simulator_busy", str(exc)))
                except (TimeoutError, StaleSimulatorLease, RemoteExecutionError) as exc:
                    code = "executor_timeout" if isinstance(exc, TimeoutError) else "executor_interrupted"
                    return end(result, TaskState.INTERRUPTED, TaskReason(code, str(exc)))
                if checkpoint is None:
                    self.tasks.change_state(task.id, TaskState.VERIFYING, _ACTOR)
                else:
                    checkpoint()
                result = replace(result, state=TaskState.VERIFYING)
                verdict = self._ingest_and_verify(task, work, download, hashes, checkpoint)
        except (OSError, IntegrityError) as exc:
            return end(result, TaskState.FAILED, TaskReason("artifact_error", str(exc)))

        result = replace(result, verdict=verdict)
        if verdict == "PASS":
            return end(result, TaskState.COMPLETED)
        return end(result, TaskState.FAILED, TaskReason(verdict, f"Independent UAV verification returned {verdict}"))

    def _execute(
        self, contract: Path, out: Path, run_id: str, timeout: float, checkpoint: Callable[[], None] | None,
    ) -> None:
        lease = self.leases.acquire(self.resource, run_id, f"af-core-{run_id}", _LEASE_S)

        def heartbeat() -> None:
            nonlocal lease
            if checkpoint is not None:
                checkpoint()
            lease = self.leases.renew(lease, _LEASE_S)

        try:
            deadline = monotonic() + timeout
            self.remote.execute(
                contract, out, run_id=run_id, token=lease.fencing_token,
                deadline=deadline, heartbeat=heartbeat,
            )
            if monotonic() >= deadline:
                raise TimeoutError("Core execution deadline expired")
            heartbeat()
        finally:
            with suppress(StaleSimulatorLease):
                self.leases.release(lease)

    def _ingest_and_verify(
        self, task: TaskDefinition, work: Path, download: Path, hashes: dict[str, str],
        checkpoint: Callable[[], None] | None,
    ) -> uav_verifier.Verdict:
        contract_hash = hashes["contract.json"]
        for directory, _, filenames in download.walk():
            for filename in sorted(filenames):
                path = directory / filename
                if path.is_symlink() or not path.is_file():
                    continue
                if checkpoint is not None:
                    checkpoint()
                name = f"evidence/{path.relative_to(download).as_posix()}"
                hashes[name] = self._save(task, name, path.read_bytes(), [contract_hash])

        materialized = work / "cas"
        (materialized / "evidence").mkdir(parents=True)
        for name, digest in hashes.items():
            path = materialized / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.artifacts.cas.get(digest))

        result = uav_verifier.verify(materialized / "evidence", materialized / "contract.json")
        if checkpoint is not None:
            checkpoint()
        hashes["verification.json"] = self._save(
            task, "verification.json", (materialized / "verification.json").read_bytes(), list(hashes.values()),
        )
        return result.verdict

    def _save(
        self, task: TaskDefinition, name: str, content: bytes, inputs: list[str],
        *, model_revision: str | None = None,
    ) -> str:
        manifest = ArtifactManifest(
            1, hashlib.sha256(content).hexdigest(), task.id, inputs, {},
            model_revision, datetime.now(UTC).isoformat(),
        )
        draft = self.artifacts.create_revision(
            content, manifest, project_id=task.project_id, logical_name=f"{task.id}/{name}",
        )
        return self.artifacts.finalize(draft.artifact_id, draft.revision).content_sha256

    def _end(
        self, result: UavRunResult, state: TaskState, reason: TaskReason | None = None,
    ) -> UavRunResult:
        if state is TaskState.FAILED and result.state is TaskState.RUNNING:
            self.tasks.finish(result.task_id, _ACTOR, passed=False, reason=reason)
        else:
            self.tasks.change_state(result.task_id, state, _ACTOR, reason=reason)
        return replace(result, state=state, reason=reason)
