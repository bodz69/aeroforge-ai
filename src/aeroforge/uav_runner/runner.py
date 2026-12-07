"""Bound a SITL attempt and finalize its evidence after container cleanup."""

import asyncio
from collections.abc import Awaitable, Callable
from functools import partial
from importlib import import_module
from pathlib import Path
from time import monotonic
from typing import Any

from aeroforge.application.uav_admission import AdmittedExperiment
from aeroforge.domain.uav import SimulatorBusy, valid_uav_id
from aeroforge.uav_runner.docker import (
    HOST_LOCK,
    DockerCall,
    SitlContainer,
    StopAllowed,
    docker_call,
    exclusive_host,
)
from aeroforge.uav_runner.evidence import ARTIFACTS, EvidenceWriter, event, finalize, record, source_hash, sync
from aeroforge.uav_runner.flight import Flight


class _Cancelled(Exception):
    pass


def _make_drone() -> Any:
    return import_module("mavsdk").System()


class _Steps:
    def __init__(
        self, out: Path, events: EvidenceWriter, cancelled: Callable[[], bool], duration_s: float,
    ) -> None:
        self.cancel_file = out / "CANCEL"
        self.events = events
        self.cancelled = cancelled
        self.deadline = monotonic() + duration_s
        self.flight: Flight | None = None

    def remaining(self, step_deadline: float) -> float:
        if self.cancelled() or self.cancel_file.exists():
            raise _Cancelled("Cancellation requested")
        if self.flight is not None:
            self.flight.check()
        remaining = min(self.deadline, step_deadline) - monotonic()
        if remaining <= 0:
            raise TimeoutError("Step or experiment deadline exceeded")
        return remaining

    def docker(self, step: str, timeout: float, call: Callable[[Callable[[], float]], str]) -> str:
        deadline = monotonic() + timeout

        def remaining() -> float:
            return self.remaining(deadline)

        event(self.events, step, "start")
        result = None
        try:
            remaining()
            result = call(remaining)
            remaining()
        except Exception as exc:
            event(self.events, step, "error", error=str(exc), result=result)
            raise
        event(self.events, step, "end", result=result)
        return result

    async def run(self, step: str, timeout: float, call: Callable[[], Awaitable[None]]) -> None:
        deadline = monotonic() + timeout
        event(self.events, step, "start")
        try:
            self.remaining(deadline)
            task = asyncio.ensure_future(call())
            try:
                while not task.done():
                    await asyncio.wait({task}, timeout=min(0.05, self.remaining(deadline)))
                task.result()
                self.remaining(deadline)
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
        except (Exception, asyncio.CancelledError) as exc:
            event(self.events, step, "error", error=str(exc))
            raise
        event(self.events, step, "end")


async def run_experiment(
    experiment: AdmittedExperiment, out: Path, run_id: str, token: int, *,
    docker: DockerCall = docker_call, drone_factory: Callable[[], Any] = _make_drone,
    stop_allowed: StopAllowed | None = None, cancelled: Callable[[], bool] = lambda: False,
    lock_path: Path = HOST_LOCK,
) -> dict[str, object]:
    if not valid_uav_id(run_id, ascii_only=True):
        raise ValueError("Run ID must be a valid Docker name suffix of up to 64 characters")
    if type(token) is not int or token < 1:
        raise ValueError("Fencing token must be a positive integer")
    contract, policy = experiment.contract, experiment.policy
    if not valid_uav_id(contract.experiment_id):
        raise ValueError("Invalid experiment ID")
    identity = {"run_id": run_id, "experiment_contract_sha256": contract.sha256}
    runner_sha256 = source_hash()
    out.mkdir(parents=True, exist_ok=True)

    with exclusive_host(lock_path):
        if any((out / name).exists() for name in (*ARTIFACTS, "manifest.json")):
            raise FileExistsError("Output directory already contains runner evidence")
        container = SitlContainer(run_id, token, docker)
        lifecycle = "INTERRUPTED"
        flight: Flight | None = None
        with (
            (out / "telemetry.jsonl").open("x", encoding="utf-8", buffering=1) as telemetry,
            (out / "events.jsonl").open("x", encoding="utf-8", buffering=1) as events,
        ):
            log_event = partial(record, events, identity=identity)
            steps = _Steps(out, log_event, cancelled, policy.max_duration_s)
            try:
                if stop_allowed is not None and not stop_allowed(run_id, token):
                    raise RuntimeError("Simulator lease is no longer current")
                image = steps.docker("inspect_image", 15, lambda remaining: container.image(
                    contract.simulator.image_digest, remaining,
                ))
                steps.docker("start_container", 25, lambda remaining: container.start(
                    image, policy.world, remaining(),
                ))
                flight = Flight(drone_factory(), partial(record, telemetry, identity=identity))
                steps.flight = flight
                await flight.fly(contract.inputs, steps.run)
                lifecycle = "COMPLETED"
            except (_Cancelled, asyncio.CancelledError) as exc:
                lifecycle = "CANCELLED"
                event(log_event, "experiment", "error", error=str(exc))
            except SimulatorBusy:
                raise
            except Exception as exc:
                event(log_event, "experiment", "error", error=str(exc))
            finally:
                try:
                    if flight is not None:
                        await flight.close()
                except Exception as exc:
                    lifecycle = "RECOVERY_FAILED"
                    event(log_event, "close_mavsdk", "error", error=str(exc))
                finally:
                    try:
                        if container.container_id is not None:
                            try:
                                event(
                                    log_event, "stop_container", "start", container_id=container.container_id, token=token,
                                )
                            finally:
                                container.stop(stop_allowed)
                            event(log_event, "stop_container", "end")
                    except Exception as exc:
                        lifecycle = "RECOVERY_FAILED"
                        event(log_event, "stop_container", "error", error=str(exc))
                    sync(telemetry)
                    sync(events)
                    with (out / "ground_truth.json").open("x", encoding="utf-8") as ground:
                        record(ground, flight.ground_truth() if flight is not None else {
                            "home_position": None, "final_position": None, "distance_to_home_m": None,
                        }, identity=identity)
                        sync(ground)
                    manifest = finalize(out, run_id, contract, runner_sha256, lifecycle)
    return manifest
