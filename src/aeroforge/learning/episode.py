"""One skill episode and asynchronous simulator follow-up."""

from dataclasses import asdict
from random import Random
from uuid import uuid4

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.role_profiles import RoleProfiles
from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.application.uav_planning import plan_mission
from aeroforge.domain.model import BudgetExceeded, ModelTimeout, ProviderError
from aeroforge.domain.task import ALLOWED_TRANSITIONS, TaskState
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db import write_transaction
from aeroforge.learning.curriculum import pick_family, select_skill
from aeroforge.learning.progress import Progress
from aeroforge.research.runner import observe
from aeroforge.skills.registry import get
from aeroforge.research.taskbank import Row, sample_train


class _UserTaskPending(Exception):
    """Abort a flight enqueue if a user arrived while the model was working."""


def run_episode(
    control: ControlPlane, gateway: Gateway, rng: Random, *, profile: str = "coder_primary", flight_every: int = 5,
    skill: str | None = None,
) -> Row:
    """Practice one train goal and return its grade, including any model_error."""
    db = control.db
    spec = get(skill if skill is not None else select_skill(db, rng))
    histories = {
        family: [bool(row["pass_strict"]) for row in store.recent_episodes(db, family, skill=spec.name)]
        for family in spec.families
    }
    selected = pick_family(histories, rng, spec.name)
    if spec.name == "plan":
        task = sample_train(rng, selected)
    else:
        samples = spec.generate("train", rng.getrandbits(64), 3)
        task = rng.choice([row for row in samples if row["family"] == selected])
    family, goal = task["family"], task["goal"]
    episode_id = uuid4().hex
    notes, digest = lessons_block(validated_uav_lessons(db, spec.name))
    store.insert_episode(db, episode_id, task, digest)
    progress = Progress(db, "LEARNING", episode_id, family, goal, spec.name)
    stages = progress.stages
    progress("goal", detail=goal)
    role = RoleProfiles.load().entries[spec.role]
    if spec.name != "plan":
        stages["guard"].status = stages["admission"].status = "skipped"
        observation = observe(task, 1, episode_id, gateway, role, profile, notes, on_stage=progress)
        outcome: Row = observation["outcome"]
        scores: Row = observation["grade"]
    else:
        try:
            plan = plan_mission(gateway, role, goal, profile, episode_id, extra_system=notes, on_stage=progress)
        except (BudgetExceeded, ModelTimeout, ProviderError) as exc:
            outcome = {"error": f"{type(exc).__name__}: {exc}"}
            scores = {"pass_strict": False, "pass_relaxed": False, "errors": ["model_error"]}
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
            scores = spec.grade(task, outcome, None)

    level: store.Level = "success" if scores["pass_strict"] else "warn"
    if "unsafe_admitted" in scores["errors"] or scores.get("false_go"):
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

    if (spec.name == "plan" and outcome.get("admission") == "ADMITTED"
            and flight_every > 0 and store.episode_count(db, "plan") % flight_every == 0):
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
