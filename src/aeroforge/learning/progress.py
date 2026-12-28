"""Publish live dashboard stages for one planning task."""

import sqlite3
from dataclasses import dataclass, field

from aeroforge.application.tasks import TaskKind
from aeroforge.infrastructure.db import learning as store
from aeroforge.research.taskbank import Row
from aeroforge.skills.registry import SKILLS


@dataclass
class Progress:
    db: sqlite3.Connection
    mode: store.Mode
    ref: str
    family: str | None
    goal: str
    skill: str = "plan"
    request_id: str | None = None
    stages: dict[str, store.Stage] = field(default_factory=store.new_stages)

    def __call__(self, stage: str, status: str = "active", detail: str | None = None) -> None:
        if stage == "goal_check" and stage not in self.stages:
            fresh = store.new_stages(goal_check=True, repair="repair" in self.stages)
            self.stages = {**fresh, **self.stages}
            self.stages["proposal"].status = "skipped"
        stages = self.stages
        for item in stages.values():
            if item.status == "active":
                item.status = "done"
        current = stages[stage]
        if status == "active" or current.at is None:
            current.at = store.now()
        current.status = status
        current.detail = detail
        if self.skill in SKILLS:
            kind: str = SKILLS[self.skill].role
        elif self.skill == "open":
            kind = "uav_open"
        elif self.skill == "auto":
            kind = "uav_router"
        else:
            kind = TaskKind.UAV_SKILL
        store.set_status(
            self.db, self.mode, ref=self.ref, kind=kind, family=self.family,
            skill=self.skill, request_id=self.request_id,
            goal=self.goal, stage=stage, stages=stages,
        )


def planning_progress(db: sqlite3.Connection, mode: store.Mode, ref: str, title: str, task: Row) -> Progress:
    progress = Progress(db, mode, ref, task["family"], title, task.get("skill", "plan"))
    if progress.skill != "plan":
        progress.stages["guard"].status = progress.stages["admission"].status = "skipped"
    for stage in ("flight", "verify", "lesson"):
        progress.stages[stage].status = "skipped"
    progress("goal", detail=task["goal"])
    return progress
