"""Publish live dashboard stages for one planning task."""

import sqlite3
from dataclasses import dataclass, field

from aeroforge.application.tasks import TaskKind
from aeroforge.infrastructure.db import learning as store
from aeroforge.research.taskbank import Row


@dataclass
class Progress:
    db: sqlite3.Connection
    mode: store.Mode
    ref: str
    family: str
    goal: str
    stages: dict[str, store.Stage] = field(default_factory=store.new_stages)

    def __call__(self, stage: str, status: str = "active", detail: str | None = None) -> None:
        stages = self.stages
        for item in stages.values():
            if item.status == "active":
                item.status = "done"
        current = stages[stage]
        if status == "active" or current.at is None:
            current.at = store.now()
        current.status = status
        current.detail = detail
        store.set_status(
            self.db, self.mode, ref=self.ref, kind=TaskKind.UAV_EXPERIMENT, family=self.family,
            goal=self.goal, stage=stage, stages=stages,
        )


def planning_progress(db: sqlite3.Connection, mode: store.Mode, ref: str, title: str, task: Row) -> Progress:
    progress = Progress(db, mode, ref, task["family"], title)
    for stage in ("flight", "verify", "lesson"):
        progress.stages[stage].status = "skipped"
    progress("goal", detail=task["goal"])
    return progress
