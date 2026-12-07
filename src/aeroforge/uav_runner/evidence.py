"""Durable, content-addressed runner evidence."""

import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path
from tempfile import mkstemp
from time import monotonic, time
from typing import TextIO

from aeroforge.domain.uav import ExperimentContract

ARTIFACTS = ("telemetry.jsonl", "events.jsonl", "ground_truth.json")
EvidenceWriter = Callable[[dict[str, object]], None]


def record(stream: TextIO, data: dict[str, object], *, identity: dict[str, str] | None = None) -> None:
    if identity is not None:
        data = {**data, **identity}
    stream.write(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")


def event(write: EvidenceWriter, step: str, state: str, **details: object) -> None:
    write({"step": step, "state": state, "monotonic_s": monotonic(), "wall_time": time(), **details})


def sync(stream: TextIO) -> None:
    stream.flush()
    os.fsync(stream.fileno())


def source_hash() -> str:
    digest = hashlib.sha256()
    for source in sorted(Path(__file__).parent.glob("*.py")):
        raw = source.read_bytes()
        digest.update(f"{source.name}\0{len(raw)}\0".encode())
        digest.update(raw)
    return digest.hexdigest()


def finalize(
    out: Path, run_id: str, contract: ExperimentContract, runner_sha256: str, lifecycle: str,
) -> dict[str, object]:
    artifacts = []
    for name in ARTIFACTS:
        with (out / name).open("rb") as stream:
            artifacts.append({
                "name": name, "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
                "bytes": os.fstat(stream.fileno()).st_size,
            })
    manifest: dict[str, object] = {
        "run_id": run_id,
        "experiment_contract_sha256": contract.sha256,
        "policy_sha256": contract.policy_ref.sha256,
        "runner_sha256": runner_sha256,
        "verifier_sha256": contract.verifier_ref.sha256,
        "simulator_image_digest": contract.simulator.image_digest,
        "artifacts": artifacts,
        "lifecycle": lifecycle,
        "status": "FINALIZED",
        "finalized_wall_time": time(),
    }
    temporary_fd, temporary_name = mkstemp(dir=out)
    temp = Path(temporary_name)
    try:
        with os.fdopen(temporary_fd, "w", encoding="utf-8") as stream:
            record(stream, manifest)
            sync(stream)
        os.replace(temp, out / "manifest.json")
    finally:
        temp.unlink(missing_ok=True)
    fd = os.open(out, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return manifest
