"""Dispatch workflows over frozen requirements through application commands and gateways."""

import json
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from itertools import count
from typing import Literal, cast
from uuid import uuid4

from aeroforge.application.artifacts import ArtifactCAS, ArtifactRevision, ArtifactService
from aeroforge.application.role_runner import RoleRunner
from aeroforge.application.slice import canonical_json, require_independent_reviewer, sha256
from aeroforge.application.tasks import FrozenRequirement, TaskDefinition, TaskKind, TaskService
from aeroforge.application.uav_pipeline import UavPipeline, UavRunResult
from aeroforge.domain.artifact import ArtifactManifest, IntegrityError
from aeroforge.domain.model import BudgetExceeded, ModelTimeout, ProviderError
from aeroforge.domain.task import TaskState
from aeroforge.domain.tools import ToolRequest, ToolResult


@dataclass(frozen=True)
class _Workflow:
    planner: TaskKind
    producer: TaskKind
    reviewer: TaskKind


_WORKFLOWS = {
    "code_change": _Workflow(TaskKind.PLANNER, TaskKind.CODE, TaskKind.REVIEWER),
}


@dataclass(frozen=True)
class TestEvidence:
    argv: tuple[str, ...]
    patch: ToolResult
    test: ToolResult | None

    @property
    def passed(self) -> bool:
        return self.patch.ok and self.test is not None and self.test.ok

    def data(self) -> dict[str, object]:
        return {**asdict(self), "passed": self.passed}


@dataclass(frozen=True)
class OrchestrationResult:
    status: Literal["PASS", "FAIL", "RETRY_WAIT", "INTERRUPTED"]
    task_ids: tuple[str, ...]
    artifact: ArtifactRevision | None = None
    test_evidence: TestEvidence | None = None
    review: ArtifactRevision | None = None
    reviewer_verdict: str | None = None
    reason: str | None = None
    uav: UavRunResult | None = None


class Orchestrator:
    def __init__(
        self, tasks: TaskService, roles: RoleRunner | None, artifacts: ArtifactService,
        requirement_cas: ArtifactCAS, *, model_profile: str, test_argv: Sequence[str] = (),
        producer_id: str = "code", reviewer_id: str = "reviewer",
        reviewer_model_profile: str | None = None,
        retrieve: Callable[[FrozenRequirement, int], Iterable[str]] | None = None,
        uav_pipeline: UavPipeline | None = None,
    ) -> None:
        if roles is not None:
            require_independent_reviewer(producer_id, reviewer_id)
            if isinstance(test_argv, str) or not test_argv or any(
                not isinstance(arg, str) or not arg for arg in test_argv
            ):
                raise ValueError("Code change workflow requires a configured test command")
        self.tasks = tasks
        self.roles = roles
        self.artifacts = artifacts
        self.requirement_cas = requirement_cas
        self.test_argv = tuple(test_argv)
        self.model_profile = model_profile
        self.reviewer_model_profile = reviewer_model_profile or model_profile
        self.producer_id = producer_id
        self.reviewer_id = reviewer_id
        self.retrieve = retrieve
        self.uav_pipeline = uav_pipeline

    def run(self, requirement_version_id: str) -> OrchestrationResult:
        """Run the workflow selected by the frozen requirement's workflow field."""
        frozen = self.tasks.frozen_requirement(requirement_version_id)
        raw = self.requirement_cas.get(frozen.sha256)
        if sha256(raw) != frozen.sha256:
            raise IntegrityError("Frozen requirement content does not match its digest")
        requirement = json.loads(raw)
        workflow_name = requirement.get("workflow") if isinstance(requirement, dict) else None
        if workflow_name == "uav_experiment":
            return self._run_uav(frozen, requirement.get("goal"))
        if not isinstance(workflow_name, str) or workflow_name not in _WORKFLOWS:
            raise ValueError(f"Unsupported workflow: {workflow_name!r}")
        roles = self.roles
        if roles is None:
            raise ValueError("Code change workflow is unconfigured")
        workflow = _WORKFLOWS[workflow_name]
        task_ids: list[str] = []
        next_attempt = count(1).__next__
        artifact = None
        tests = None
        try:
            with self._task(frozen, workflow.planner, "planner", task_ids) as planner:
                plan = roles.run(
                    planner, model_profile=self.model_profile, next_attempt=next_attempt,
                    requirement=requirement, evidence={},
                    retrieved_chunks=self._retrieve(roles, frozen, workflow.planner),
                )
                self.tasks.finish(planner.id, "planner", passed=True)

            with self._task(frozen, workflow.producer, self.producer_id, task_ids) as producer:
                applied: ToolResult | None = None

                def submit_edits(edits: object, attempt: int) -> ToolResult:
                    nonlocal applied
                    applied = roles.tools.call(ToolRequest(
                        "repo.write_files", {"edits": edits}, producer.kind.value, producer.project_id,
                        producer.id, f"apply-proposal-{attempt}",
                    ))
                    return applied

                proposal = roles.run(
                    producer, model_profile=self.model_profile, next_attempt=next_attempt,
                    requirement=requirement, evidence={"plan": plan.parsed},
                    retrieved_chunks=self._retrieve(roles, frozen, workflow.producer),
                    submit_edits=submit_edits,
                )
                assert applied is not None and applied.output is not None
                patch = applied.output
                artifact = self._save(
                    roles, producer, "proposal.diff", patch.encode(), proposal.model_revision, [frozen.sha256],
                )
                tests = self._test(roles, producer, applied, artifact.content_sha256)
                self.tasks.finish(producer.id, self.producer_id, passed=tests.passed)

            with self._task(frozen, workflow.reviewer, self.reviewer_id, task_ids) as reviewer:
                response = roles.run(
                    reviewer, model_profile=self.reviewer_model_profile, next_attempt=next_attempt,
                    requirement=requirement,
                    evidence={
                        "artifact": {"sha256": artifact.content_sha256, "patch": patch},
                        "deterministic_tests": tests.data(),
                    },
                )
                verdict = cast(dict[str, object], response.parsed)
                decision = cast(str, verdict["verdict"])
                passed = tests.passed and decision == "APPROVE"
                review = self._save(roles, reviewer, "review.json", canonical_json({
                    "producer_id": self.producer_id,
                    "producer_task_id": producer.id,
                    "reviewer_id": self.reviewer_id,
                    "reviewer_task_id": reviewer.id,
                    "artifact_sha256": artifact.content_sha256,
                    "deterministic_tests": tests.data(),
                    "workflow_verdict": "PASS" if passed else "FAIL",
                    "verdict": decision,
                    "findings": verdict["findings"],
                }), response.model_revision, [frozen.sha256, artifact.content_sha256])
                self.tasks.finish(reviewer.id, self.reviewer_id, passed=passed)
        except (BudgetExceeded, ModelTimeout, ProviderError) as exc:
            return OrchestrationResult(
                "RETRY_WAIT", tuple(task_ids), artifact, tests, reason=str(exc),
            )
        return OrchestrationResult(
            "PASS" if passed else "FAIL", tuple(task_ids), artifact, tests, review, decision,
        )

    def _run_uav(self, frozen: FrozenRequirement, goal: object) -> OrchestrationResult:
        if self.uav_pipeline is None:
            raise ValueError("UAV experiment workflow is unconfigured")
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("UAV experiment workflow requires a goal")
        task = TaskDefinition(uuid4().hex, frozen.project_id, frozen.id, TaskKind.UAV_EXPERIMENT)
        result = self.uav_pipeline.run(task, goal, self.model_profile)
        status: Literal["PASS", "FAIL", "RETRY_WAIT", "INTERRUPTED"]
        match result.state:
            case TaskState.COMPLETED:
                status = "PASS"
            case TaskState.RETRY_WAIT:
                status = "RETRY_WAIT"
            case TaskState.INTERRUPTED:
                status = "INTERRUPTED"
            case _:
                status = "FAIL"
        return OrchestrationResult(
            status, (task.id,), reason=result.reason.detail if result.reason else None, uav=result,
        )

    def _retrieve(self, roles: RoleRunner, frozen: FrozenRequirement, role: TaskKind) -> Iterable[str]:
        limit = roles.profiles.entries[role].context_policy.max_retrieved_chunks
        if self.retrieve is None or not limit:
            return ()
        return self.retrieve(frozen, limit)

    @contextmanager
    def _task(
        self, frozen: FrozenRequirement, kind: TaskKind, actor: str, ids: list[str],
    ) -> Iterator[TaskDefinition]:
        task = TaskDefinition(uuid4().hex, frozen.project_id, frozen.id, kind)
        self.tasks.start(task, actor)
        ids.append(task.id)
        try:
            yield task
        except Exception:
            self.tasks.change_state(task.id, TaskState.RETRY_WAIT, actor)
            raise

    def _test(
        self, roles: RoleRunner, producer: TaskDefinition, applied: ToolResult, patch_sha256: str,
    ) -> TestEvidence:
        test = roles.tools.call(ToolRequest(
            "test.run", {"argv": list(self.test_argv)}, producer.kind.value, producer.project_id,
            producer.id, "required-tests",
        ))
        return TestEvidence(self.test_argv, replace(applied, output=patch_sha256), test)

    def _save(
        self, roles: RoleRunner, task: TaskDefinition, name: str, content: bytes,
        model_revision: str, inputs: list[str],
    ) -> ArtifactRevision:
        manifest = ArtifactManifest(
            1, sha256(content), task.id, inputs, {"tool_policy": roles.tools.policy_sha256},
            model_revision, datetime.now(UTC).isoformat(),
        )
        draft = self.artifacts.create_revision(
            content, manifest, project_id=task.project_id, logical_name=f"{task.id}/{name}",
        )
        return self.artifacts.finalize(draft.artifact_id, draft.revision)
