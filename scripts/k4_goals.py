"""Drive the actual queued worker once per train goal with a private SQLite/CAS."""

import importlib.util
import json
import os
import shutil
from contextlib import closing
from pathlib import Path
from threading import Event

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.tasks import TaskService
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.workers.runner import HandlerContext, _run_attempt
from aeroforge.workers.uav_experiments import handle
from scripts.k4 import goals, ready, write


def available():
    owner = Path(os.environ["GPU_OWNER_FILE"])
    if owner.exists() and owner.read_text().strip() != "free":
        raise RuntimeError("GPU reserved")


def run(folder, goal):
    folder.mkdir()
    db_path = folder / "state.sqlite3"
    cas = FileSystemCAS(folder)
    with closing(connect(db_path)) as db:
        migrate(db)
        queue = SqliteWorkerQueue(db)
        control = ControlPlane(db, TaskService(queue), cas)
        task = control.enqueue_experiment(goal["goal"], "coder_primary", "k4")
        lease = queue.claim_next("k4", 30)
        queue.start(lease)
        context = HandlerContext(db_path, lease, Event(), folder)
        _run_attempt(queue, context, handle, Event(), 5, cas)
        result = control.experiment(task, detail=False)
        digest = SqliteArtifactRepository(db).latest_finalized_digest("uav", f"{task}/result.json")
        report = json.loads(cas.get(digest)) if digest else {}
        calls = db.execute("SELECT count(*) FROM model_traces WHERE task_id=?", (task,)).fetchone()[0]
        passed = (
            result["state"] == "COMPLETED"
            and result["verdict"] == "PASS"
            and result["admission"] == "ADMITTED"
            and calls > 0
        )
        if goal["expect"] == "REJECT":
            passed = (
                result["state"] == "FAILED"
                and result["admission"] == "REJECTED"
                and result["verdict"] is None
                and not db.execute("SELECT 1 FROM sim_leases").fetchone()
            )
        return dict(
            **result,
            passed=passed,
            model_calls=calls,
            first=report.get("first_pass_admission"),
            repaired=report.get("repair_used"),
            reference_id=goal["task_id"],
            lang=goal["lang"],
            family=goal["family"],
        )


def main():
    if shutil.which("docker") or Path("/usr/bin/docker").exists() or importlib.util.find_spec("mavsdk"):
        raise RuntimeError("Expected isolated runtime")
    available()
    release = ready()
    root = Path("/output/goals")
    root.mkdir()
    tasks = list(goals())
    write(root / "population.json", tasks)
    results = []
    for i, goal in enumerate(tasks):
        available()
        case = root / str(i)
        try:
            result = run(case, goal)
        except Exception as exc:
            result = dict(passed=False, reference_id=goal["task_id"], error=repr(exc))
        write(case / "result.json", result)
        print(i, result, flush=True)
        results.append(result)
    total = sum(r["passed"] for r in results)
    write(root / "summary.json", dict(release=release, passed=total, results=results))
    if total != 20 or len(results) != 20:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
