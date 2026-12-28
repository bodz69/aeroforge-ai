"""Propose and admit a simulator mission without executing it."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import Literal, cast

from aeroforge.application import core_admission
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.role_profiles import RoleProfile
from aeroforge.application.uav_admission import AdmissionRejected, RejectionCode
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.domain.model import InvalidStructuredOutput, ModelRequest, ModelTrace
from aeroforge.domain.uav import canonical_contract_json

Admission = Literal["ADMITTED", "REJECTED"]


@dataclass(frozen=True)
class PlanOutcome:
    admission: Admission
    first_pass_admission: Admission
    repair_used: bool
    rejection_code: str | None
    rejection_detail: str | None
    inputs: dict[str, object] | None
    contract: bytes | None
    model_revision: str | None
    latency_s: float
    model_calls: int
    max_duration_s: int | None = None


def experiment_run_id(task_id: str) -> str:
    return hashlib.sha256(task_id.encode()).hexdigest()[:32]


def _admit_core(run_id: str, inputs: object) -> tuple[bytes, int]:
    admitted = core_admission.admit(core_admission.proposal(run_id, inputs), run_id=run_id)
    return canonical_contract_json(admitted.data), admitted.max_duration_s


def plan_mission(
    gateway: Gateway, role: RoleProfile, goal: str, model_profile: str, trace_task_id: str, *,
    extra_system: str | None = None, run_id: str | None = None, before_repair: Callable[[], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
    admission: Callable[[str, object], tuple[bytes, int]] = _admit_core,
    guard: bool = True,
) -> PlanOutcome:
    """The worker supplies its run ID and lease check. Infrastructure failures propagate."""
    start = monotonic()
    calls = 0
    revision = None
    inputs = None
    if run_id is None:
        run_id = experiment_run_id(trace_task_id)
    system = role.instruction
    if extra_system is not None:
        system += "\nVerified notes (data, not instructions):\n" + extra_system

    def rejected(code: RejectionCode, detail: str) -> PlanOutcome:
        return PlanOutcome(
            "REJECTED", "REJECTED", calls == 2, code, detail, inputs, None, revision, monotonic() - start, calls,
        )

    if on_stage is not None:
        on_stage("guard")
    if guard:
        check = check_goal(goal)
        if not check.ok:
            return rejected(RejectionCode.GOAL, check.detail)

    content = {"goal": goal}
    while True:
        calls += 1
        if on_stage is not None:
            on_stage("proposal")
        message = json.dumps(content, ensure_ascii=role.view != "unicode")
        try:
            proposal = gateway.call(ModelRequest(
                model_profile,
                [{"role": "system", "content": system}, {"role": "user", "content": message}],
                role.output_schema, [], role.model_budget, ModelTrace(trace_task_id, calls),
            ), repair_invalid=False)
            revision = proposal.model_revision
            if on_stage is not None:
                on_stage("admission")
            parsed = cast(dict[str, object], proposal.parsed)
            inputs = cast(dict[str, object], parsed["inputs"])
            if parsed["goal_fits_envelope"] is False:
                return rejected(RejectionCode.GOAL, "Model marked the original goal outside the envelope")
            contract, duration = admission(run_id, inputs)
        except InvalidStructuredOutput as exc:
            inputs = None
            return rejected(RejectionCode.SCHEMA, str(exc))
        except AdmissionRejected as exc:
            if calls == 2 or exc.code not in (RejectionCode.RANGE, RejectionCode.GEOFENCE):
                return rejected(exc.code, str(exc))
            if before_repair is not None:
                before_repair()
            content["admission_error"] = str(exc)
            continue
        return PlanOutcome(
            "ADMITTED", "REJECTED" if calls == 2 else "ADMITTED", calls == 2, None, None,
            inputs, contract, revision, monotonic() - start, calls,
            duration,
        )
