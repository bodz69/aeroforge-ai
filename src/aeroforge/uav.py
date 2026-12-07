"""Command-line entry point for proposing and verifying a simulator experiment."""

import argparse
import json
from contextlib import closing
from pathlib import Path

from aeroforge.application.artifacts import ArtifactService
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.orchestrator import Orchestrator
from aeroforge.application.tasks import TaskService
from aeroforge.application.uav_pipeline import UavPipeline, UavRunResult
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate, write_transaction
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.infrastructure.ssh_remote_executor import SshRemoteExecutor


def run(data_dir: Path, profile: str, goal: str) -> UavRunResult:
    registry = ModelRegistry.load()
    if profile not in registry.entries:
        raise ValueError(f"Unknown model profile: {profile}")
    remote = SshRemoteExecutor()
    data_dir.mkdir(parents=True, exist_ok=True)
    cas = FileSystemCAS(data_dir)
    requirement = json.dumps({"workflow": "uav_experiment", "goal": goal}, sort_keys=True).encode()
    digest = cas.put(requirement).name
    requirement_id = f"uav-{digest}"
    with closing(connect(data_dir / "uav.sqlite3")) as db:
        migrate(db)
        with write_transaction(db):
            db.execute("INSERT OR IGNORE INTO projects (id) VALUES ('uav')")
            db.execute(
                "INSERT OR IGNORE INTO requirement_versions (id, project_id, frozen, sha256) "
                "VALUES (?, 'uav', 1, ?)",
                (requirement_id, digest),
            )
        tasks = TaskService(SqliteTaskRepository(db))
        artifacts = ArtifactService(SqliteArtifactRepository(db), cas)
        gateway = Gateway(registry, {"ollama": OllamaProvider()}, SqliteModelTraces(db).write)
        pipeline = UavPipeline(tasks, gateway, artifacts, SqliteSimulatorLeases(db), remote, resource=remote.host)
        result = Orchestrator(
            tasks, None, artifacts, cas, model_profile=profile, uav_pipeline=pipeline,
        ).run(requirement_id)
        assert result.uav is not None
        return result.uav


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True, dest="command")
    command = commands.add_parser("run")
    command.add_argument("--data-dir", required=True, type=Path)
    command.add_argument("--profile", required=True)
    command.add_argument("--goal", required=True)
    args = parser.parse_args()
    try:
        result = run(args.data_dir, args.profile, args.goal)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps({
        "task_id": result.task_id,
        "run_id": result.run_id,
        "admission": result.admission,
        "verdict": result.verdict,
        "artifact_hashes": result.artifact_hashes,
    }))
    return 0 if result.verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
