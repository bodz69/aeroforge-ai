"""Practice UAV planning between user tasks, or inspect the current practice state."""

import argparse
import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import date, datetime, time, timedelta
from math import isfinite
from pathlib import Path
from random import Random
from threading import Event

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.tasks import TaskKind, TaskService
from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.learning.episode import reconcile_flights, run_episode
from aeroforge.learning.evaluation import evaluate
from aeroforge.learning.gate import evaluate_candidate
from aeroforge.learning.gpu import Window, gpu_delay, parse_window
from aeroforge.learning.miner import mine
from aeroforge.ops.lifecycle import stop_on_sigterm
from aeroforge.research.taskbank import BANK

DEFAULT_ROOT = Path("/opt/aeroforge/research")


def seconds_to_midnight() -> float:
    tomorrow = date.today() + timedelta(days=1)
    return max(0.0, datetime.combine(tomorrow, time.min).timestamp() - datetime.now().timestamp())


def wait_for_gpu(
    db: sqlite3.Connection, stop: Event, window: Window, min_free_vram_mb: int, *, once: bool = False,
) -> bool:
    while not stop.is_set():
        blocked = gpu_delay(window, min_free_vram_mb)
        if blocked is None:
            return not stop.is_set()
        goal, delay = blocked
        store.set_status(db, "IDLE", goal=goal)
        if once or stop.wait(delay):
            break
    return False


def _review_one(control: ControlPlane, gateway: Gateway, profile: str, ready: Callable[[], bool]) -> None:
    db = control.db
    # Review fresh drafts first, then retry the least recently evaluated candidate.
    pending = db.execute(
        """SELECT lesson_id, family FROM uav_lesson_meta m JOIN lesson_candidates USING (lesson_id)
           WHERE status = 'CANDIDATE'
           ORDER BY gate_json IS NOT NULL,
                    (SELECT max(event_id) FROM aero_events WHERE ref = m.lesson_id AND type = 'lesson'),
                    m.rowid LIMIT 1"""
    ).fetchone()
    if pending is None or not ready():
        return
    lesson_id, family = pending
    stages = store.new_stages()
    store.set_status(db, "LEARNING", ref=lesson_id, family=family, stage="lesson", stages=stages)
    rows = [json.loads(line) for line in (BANK / "dev_v1.jsonl").read_bytes().splitlines()]
    report = evaluate_candidate(db, control.cas, gateway, lesson_id, profile, rows)
    stages["lesson"].status = "done"
    stages["lesson"].detail = report["verdict"]
    store.set_status(db, "LEARNING", ref=lesson_id, family=family, stage="lesson", stages=stages)


def _eval_due(db: sqlite3.Connection, interval: int) -> bool:
    """Recover a scheduled holdout if the daemon stopped at an episode boundary."""
    if not interval:
        return False
    count, finished = db.execute(
        "SELECT count(*), max(finished_at) FROM learning_episodes WHERE split = 'train' AND finished_at IS NOT NULL"
    ).fetchone()
    if not count or count % interval:
        return False
    return db.execute(
        "SELECT 1 FROM eval_runs WHERE split = 'holdout' AND created_at >= ? LIMIT 1", (finished,),
    ).fetchone() is None


def run_loop(
    control: ControlPlane, gateway: Gateway, stop: Event, *, profile: str = "coder_primary",
    budget_per_day: int = 200, pause_s: float = 20, flight_every: int = 5, once: bool = False,
    eval_every: int = 300, research_root: Path = DEFAULT_ROOT, window: Window = None,
    min_free_vram_mb: int = 7600,
) -> None:
    db = control.db
    rng = Random()

    def ready() -> bool:
        if stop.is_set() or control.pending_user_experiment() is not None:
            return False
        return (wait_for_gpu(db, stop, window, min_free_vram_mb, once=once)
                and control.pending_user_experiment() is None)

    eval_due = _eval_due(db, eval_every)
    try:
        while not stop.is_set():
            reconcile_flights(control)
            delay = pause_s
            pending = control.pending_user_experiment()
            if pending is not None:
                task_id, goal = pending
                store.set_status(db, "USER_TASK", ref=task_id, kind=TaskKind.UAV_EXPERIMENT, goal=goal)
            elif not eval_due and store.daily_episode_count(db) >= budget_per_day:
                store.set_status(db, "IDLE")
                delay = seconds_to_midnight()
            elif not eval_due and ready():
                scores = run_episode(control, gateway, rng, profile=profile, flight_every=flight_every)
                if "model_error" in scores["errors"]:
                    delay = 60
                eval_due = _eval_due(db, eval_every)
                if ready():
                    mine(db, gateway, profile)
                    _review_one(control, gateway, profile, ready)
            if eval_due and ready():
                evaluate(db, research_root, profile=profile)
                eval_due = False
            if once or stop.is_set():
                break
            stop.wait(delay)
    finally:
        if stop.is_set():
            store.set_status(db, "IDLE")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m aeroforge.learning")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    holdout = commands.add_parser("evaluate")
    holdout.add_argument("--root", type=Path, required=True)
    holdout.add_argument("--repeats", type=int, default=1)
    for command in (run, holdout):
        command.add_argument("--profile", default="coder_primary")
        command.add_argument("--window", type=parse_window, default="")
        command.add_argument("--min-free-vram-mb", type=int, default=7600)
    run.add_argument("--eval-every", type=int, default=300)
    run.add_argument("--research-root", type=Path, default=DEFAULT_ROOT)
    run.add_argument("--budget-per-day", type=int, default=200)
    run.add_argument("--pause-s", type=float, default=20)
    run.add_argument("--flight-every", type=int, default=5)
    run.add_argument("--once", action="store_true")
    export = commands.add_parser("export-lessons")
    export.add_argument("--out", type=Path, required=True)
    for command in (run, holdout, export, commands.add_parser("status")):
        command.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    with closing(connect(args.data_dir / "state.sqlite3")) as db:
        migrate(db)
        if args.command == "status":
            print(json.dumps(store.get_status(db), ensure_ascii=False))
        elif args.command == "export-lessons":
            notes, _ = lessons_block(validated_uav_lessons(db))
            args.out.write_bytes((notes or "").encode())
        else:
            if args.min_free_vram_mb < 0:
                parser.error("minimum free VRAM must be nonnegative")
            registry = ModelRegistry.load()
            if args.profile not in registry.entries:
                parser.error(f"Unknown model profile: {args.profile}")
            stop = Event()
            if args.command == "evaluate":
                if args.repeats < 1:
                    parser.error("repeats must be positive")
                with stop_on_sigterm(stop):
                    if wait_for_gpu(db, stop, args.window, args.min_free_vram_mb):
                        print(evaluate(db, args.root, args.repeats, args.profile))
                return 0
            limits = (args.budget_per_day, args.pause_s, args.flight_every, args.eval_every)
            if min(limits) < 0 or not isfinite(args.pause_s):
                parser.error("budget, pause and intervals must be finite and nonnegative")
            control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(args.data_dir))
            gateway = Gateway(registry, {"ollama": OllamaProvider()}, SqliteModelTraces(db).write)
            with stop_on_sigterm(stop):
                run_loop(
                    control, gateway, stop, profile=args.profile, budget_per_day=args.budget_per_day,
                    pause_s=args.pause_s, flight_every=args.flight_every, once=args.once,
                    eval_every=args.eval_every, research_root=args.research_root, window=args.window,
                    min_free_vram_mb=args.min_free_vram_mb,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
