"""One skill episode and asynchronous simulator follow-up."""

import json
from dataclasses import asdict
from functools import cache
from random import Random
from uuid import uuid4

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.domain.model import BudgetExceeded, ModelTimeout, ProviderError
from aeroforge.domain.task import ALLOWED_TRANSITIONS, TaskState
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db import write_transaction
from aeroforge.learning.curriculum import pick_family, select_skill
from aeroforge.learning.evaluation import bank_path
from aeroforge.learning.progress import Progress
from aeroforge.research.runner import observe
from aeroforge.skills.plan import planner
from aeroforge.skills.registry import default_format, get, profile_for, role_for
from aeroforge.research.taskbank import Row, sample_train


@cache
def frozen_goals(skill: str) -> frozenset[str]:
    """Goals of the frozen dev and holdout banks, which practice must never reuse."""
    goals: set[str] = set()
    for split in ("dev", "holdout"):
        path = bank_path(skill, split)
        if path.exists():
            goals.update(json.loads(line)["goal"] for line in path.read_text(encoding="utf-8").splitlines() if line)
    return frozenset(goals)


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
    frozen = frozen_goals(spec.name)
    for _ in range(50):
        # Train shares the dev parameter pool, so drop exact copies of frozen evaluation goals.
        if spec.name == "plan":
            task = sample_train(rng, selected)
        else:
            samples = spec.generate("train", rng.getrandbits(64), 3)
            task = rng.choice([row for row in samples if row["family"] == selected])
        if task["goal"] not in frozen:
            break
    else:
        raise RuntimeError(f"Could not sample a {spec.name} train goal outside the frozen banks")
    family, goal = task["family"], task["goal"]
    episode_id = uuid4().hex
    answer_format = default_format(spec.name)
    profile = profile_for(answer_format, profile, spec.name)
    role = role_for(spec.name, answer_format=answer_format, schema_dir=gateway.schema_dir)
    # Text lessons were validated only with v1, as for live requests.
    lessons = validated_uav_lessons(db, spec.name) if answer_format == "v1" else []
    notes, digest = lessons_block(lessons)
    store.insert_episode(db, episode_id, task, digest)
    progress = Progress(db, "LEARNING", episode_id, family, goal, spec.name)
    stages = progress.stages
    progress("goal", detail=goal)
    if spec.name != "plan":
        stages["guard"].status = stages["admission"].status = "skipped"
        observation = observe(task, 1, episode_id, gateway, role, profile, notes, on_stage=progress)
        outcome: Row = observation["outcome"]
        scores: Row = observation["grade"]
    else:
        try:
            plan = planner(gateway, role, goal, profile, episode_id, extra_system=notes, on_stage=progress)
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
