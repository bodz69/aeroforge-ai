"""One planning episode and asynchronous simulator follow-up."""

from dataclasses import asdict
from random import Random
from uuid import uuid4

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.role_profiles import RoleProfiles
from aeroforge.application.tasks import TaskKind
from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.application.uav_planning import plan_mission
from aeroforge.domain.model import BudgetExceeded, ModelTimeout, ProviderError
from aeroforge.domain.task import ALLOWED_TRANSITIONS, TaskState
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db import write_transaction
from aeroforge.learning.curriculum import TRAIN_FAMILIES, pick_family
from aeroforge.research.grader import grade
from aeroforge.research.taskbank import Row, sample_train


class _UserTaskPending(Exception):
    """Abort a flight enqueue if a user arrived while the model was working."""


def run_episode(
    control: ControlPlane, gateway: Gateway, rng: Random, *, profile: str = "coder_primary", flight_every: int = 5,
) -> Row:
    """Practice one train goal and return its grade, including any model_error."""
    db = control.db
    histories = {
        family: [bool(row["pass_strict"]) for row in store.recent_episodes(db, family)]
        for family in TRAIN_FAMILIES
    }
    task = sample_train(rng, pick_family(histories, rng))
    family, goal = task["family"], task["goal"]
    episode_id = uuid4().hex
    notes, digest = lessons_block(validated_uav_lessons(db))
    store.insert_episode(db, episode_id, task, digest)
    stages = store.new_stages()

    def progress(stage: str, status: str = "active", detail: str | None = None) -> None:
        for item in stages.values():
            if item.status == "active":
                item.status = "done"
        current = stages[stage]
        if status == "active" or current.at is None:
            current.at = store.now()
        current.status = status
        current.detail = detail
        store.set_status(
            db, "LEARNING", ref=episode_id, kind=TaskKind.UAV_EXPERIMENT, family=family,
            goal=goal, stage=stage, stages=stages,
        )

    progress("goal", detail=goal)
    role = RoleProfiles.load().entries[TaskKind.UAV_EXPERIMENT]
    try:
        plan = plan_mission(gateway, role, goal, profile, episode_id, extra_system=notes, on_stage=progress)
    except (BudgetExceeded, ModelTimeout, ProviderError) as exc:
        outcome: Row = {"error": f"{type(exc).__name__}: {exc}"}
        scores: Row = {"pass_strict": False, "pass_relaxed": False, "errors": ["model_error"]}
        stages["proposal"].status = "error"
        stages["proposal"].detail = outcome["error"]
        stages["admission"].status = "skipped"
    else:
        outcome = asdict(plan)
        if plan.contract is not None:
            outcome["contract"] = plan.contract.decode()
        if not plan.model_calls:
            stages["guard"].detail = plan.rejection_detail
            stages["proposal"].status = "skipped"
        if stages["admission"].status == "pending":
            stages["admission"].status = "skipped"
        stages["admission"].detail = plan.rejection_detail or plan.admission
        progress("grade")
        scores = grade(task, outcome)
        if task["expect"] == "REJECT":
            scores.update(pass_strict=scores["pass"], pass_relaxed=scores["pass"])

    level: store.Level = "success" if scores["pass_strict"] else "warn"
    if "unsafe_admitted" in scores["errors"]:
        level = "error"
    detail = ", ".join(scores["errors"]) or "PASS"

    def finish(flight_id: str | None) -> None:
        # For tier B this runs inside the queue transaction, so no flight can lose its episode.
        if flight_id and control.pending_user_experiment() is not None:
            raise _UserTaskPending
        store.finish_episode(db, episode_id, outcome, scores, flight_id)
        store.append_event(db, level, "episode", f"{family} · {detail}", episode_id)
        if not flight_id:
            stages["flight"].status = stages["verify"].status = "skipped"
        progress("grade", "done", detail)
        if flight_id:
            progress("flight", detail=flight_id)

    if outcome.get("admission") == "ADMITTED" and flight_every > 0 and store.episode_count(db) % flight_every == 0:
        try:
            control.enqueue_experiment(goal, profile, "learner", on_enqueue=finish)
            return scores
        except _UserTaskPending:
            pass
    with write_transaction(db):
        finish(None)
    return scores


def reconcile_flights(control: ControlPlane) -> None:
    db = control.db
    for episode_id, task_id in store.pending_flights(db):
        state = control.tasks.repository.get(task_id).state
        if ALLOWED_TRANSITIONS[state]:
            continue
        experiment = control.experiment(task_id, detail=False)
        verdict = str(experiment["verdict"] or "NOT_VERIFIED")
        level: store.Level = "success" if verdict == "PASS" and state == TaskState.COMPLETED else "warn"
        with write_transaction(db):
            if store.set_flight_verdict(db, episode_id, verdict):
                store.append_event(db, level, "flight", f"{task_id} · {state} · {verdict}", episode_id)
