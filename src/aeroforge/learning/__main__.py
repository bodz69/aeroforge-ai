"""Practice UAV planning between user tasks, or inspect the current practice state."""

import argparse
import json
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
from aeroforge.ops.lifecycle import stop_on_sigterm


def seconds_to_midnight() -> float:
    tomorrow = date.today() + timedelta(days=1)
    return max(0.0, datetime.combine(tomorrow, time.min).timestamp() - datetime.now().timestamp())


def run_loop(
    control: ControlPlane, gateway: Gateway, stop: Event, *, profile: str = "coder_primary",
    budget_per_day: int = 200, pause_s: float = 20, flight_every: int = 5, once: bool = False,
) -> None:
    db = control.db
    rng = Random()
    try:
        while not stop.is_set():
            reconcile_flights(control)
            delay = pause_s
            pending = control.pending_user_experiment()
            if pending is not None:
                task_id, goal = pending
                store.set_status(db, "USER_TASK", ref=task_id, kind=TaskKind.UAV_EXPERIMENT, goal=goal)
            elif store.daily_episode_count(db) >= budget_per_day:
                store.set_status(db, "IDLE")
                delay = seconds_to_midnight()
            elif not stop.is_set():
                scores = run_episode(control, gateway, rng, profile=profile, flight_every=flight_every)
                if "model_error" in scores["errors"]:
                    delay = 60
            if once:
                break
            stop.wait(delay)
    finally:
        if stop.is_set():
            store.set_status(db, "IDLE")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m aeroforge.learning")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--profile", default="coder_primary")
    run.add_argument("--budget-per-day", type=int, default=200)
    run.add_argument("--pause-s", type=float, default=20)
    run.add_argument("--flight-every", type=int, default=5)
    run.add_argument("--once", action="store_true")
    export = commands.add_parser("export-lessons")
    export.add_argument("--out", type=Path, required=True)
    for command in (run, export, commands.add_parser("status")):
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
            if min(args.budget_per_day, args.pause_s, args.flight_every) < 0 or not isfinite(args.pause_s):
                parser.error("budget, pause and flight interval must be finite and nonnegative")
            registry = ModelRegistry.load()
            if args.profile not in registry.entries:
                parser.error(f"Unknown model profile: {args.profile}")
            control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(args.data_dir))
            gateway = Gateway(registry, {"ollama": OllamaProvider()}, SqliteModelTraces(db).write)
            stop = Event()
            with stop_on_sigterm(stop):
                run_loop(
                    control, gateway, stop, profile=args.profile, budget_per_day=args.budget_per_day,
                    pause_s=args.pause_s, flight_every=args.flight_every, once=args.once,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
