"""Durable worker handler for queued UAV experiments."""

import os
from contextlib import closing
from pathlib import Path

from aeroforge.application.artifacts import ArtifactService
from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.tasks import TaskService
from aeroforge.application.uav_admission import AdmissionRejected, RejectionCode
from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.application.uav_pipeline import UavPipeline
from aeroforge.domain.uav import SimulatorBusy
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.db.sim_leases import SqliteSimulatorLeases
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.skills.registry import default_format, profile_for, role_for
from aeroforge.workers.runner import HandlerContext


def handle(context: HandlerContext) -> None:
    database = Path(context.database)
    cas = FileSystemCAS(context.data_dir if context.data_dir is not None else database.parent)
    with closing(connect(database)) as db:
        queue = SqliteWorkerQueue(db)

        def checkpoint() -> None:
            if context.stop_requested.is_set() or queue.heartbeat(context.lease):
                raise InterruptedError("Experiment attempt stopped")

        tasks = TaskService(SqliteTaskRepository(db))
        task, goal, profile = ControlPlane(db, tasks, cas).experiment_input(context.lease.task_id)
        answer_format = default_format("plan")
        profile = profile_for(answer_format, profile)
        registry = ModelRegistry.load()
        if profile not in registry.entries:
            raise ValueError(f"Unknown model profile: {profile}")
        remote = CoreExecutor()
        artifacts = SqliteArtifactRepository(db, write_guard=lambda: queue.require_running(context.lease))
        pipeline = UavPipeline(
            tasks, Gateway(registry, {"ollama": OllamaProvider()}, SqliteModelTraces(db).write),
            ArtifactService(artifacts, cas), SqliteSimulatorLeases(db), remote, resource=remote.host,
            role=role_for("plan", answer_format=answer_format),
        )
        notes = None
        if answer_format == "v1" and os.getenv("AEROFORGE_UAV_LESSONS") != "off":
            notes, _ = lessons_block(validated_uav_lessons(db))
        result = pipeline.run_attempt(
            task, goal, profile, checkpoint, fencing_token=context.lease.token, extra_system=notes,
        )
        if result.verdict is not None:
            return
        reason = result.reason
        if reason is not None:
            if result.admission == "REJECTED":
                raise AdmissionRejected(RejectionCode(reason.code), reason.detail)
            if reason.code == "simulator_busy":
                raise SimulatorBusy(reason.detail)
            raise RuntimeError(reason.detail)
        raise RuntimeError(result.state)
