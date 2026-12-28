"""Additional MU7 artifacts, finalized together under the simulator lease."""

from collections.abc import Callable
from aeroforge.core.fc.memory import Memory
from aeroforge.core_runner_v3.incidents import Incident
import json
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from types import TracebackType

from aeroforge.application.core_admission import Admitted, Row
from aeroforge.application.core_admission_v3 import runner_sha256
from aeroforge.core_runner_v3.vehicle_log import tables
from aeroforge.core_runner.recording import Recorder as Base
from aeroforge.domain.core_release import digest
from aeroforge.domain.uav import canonical_contract_json as encode


def publish(path: Path, data: Row) -> None:
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as temp:
        json.dump(data, temp, allow_nan=False)
        temp.flush()
        os.fsync(temp.fileno())
    os.replace(temp.name, path)


class Recorder(Base):
    incident_type = Incident
    observe: Callable[[int, Memory, list[float]], None] | None = None

    def __init__(self, out: Path, experiment: Admitted, token: int):
        super().__init__(out, experiment, token)
        self.last: tuple[tuple[float, float, float], int, str] | None = None
        self.targets: list[Row] = []
        self.incident: Row = {}
        self.commands: list[tuple[float, Row]] = []
        self.extra: list[str] = []
        self.host_wait = 0.0

    def __enter__(self) -> "Recorder":
        super().__enter__()
        return self

    def target(self, point: tuple[float, float, float], index: int, mode: str) -> None:
        if not self.targets or (point, index, mode) != self.last:
            self.targets.append(dict(sim_s=self.t, point=point, index=index, mode=mode))
            self.last = point, index, mode

    def __exit__(
        self,
        typ: type[BaseException] | None,
        error: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        with self.stack:
            if error:
                self.event("run", "error", detail=str(error))
            truth = dict(
                **self.bindings,
                ticks=self.horizontal,
                targets=self.targets,
                elapsed_s=self.t,
                energy_wh=self.wh,
            )
            self.files["ground_truth.json"].write(encode(truth) + b"\n")
            for stream in self.files.values():
                stream.flush()
                os.fsync(stream.fileno())
        publish(self.out / "incident.json", self.incident)
        samples = [
            json.loads(line)
            for line in (self.out / "telemetry.jsonl").read_bytes().splitlines()
        ]
        for name, raw in tables(samples, self.commands).items():
            (self.out / name).write_bytes(raw)
            self.extra.append(name)
        artifacts = []
        for name in [*self.files, "incident.json", *self.extra]:
            raw = (self.out / name).read_bytes()
            artifacts.append(dict(name=name, bytes=len(raw), sha256=digest(raw)))
        publish(
            self.out / "manifest.json",
            dict(
                **self.bindings,
                **self.references,
                artifacts=artifacts,
                runner_sha256=runner_sha256(),
                lifecycle=self.lifecycle,
                status="FINALIZED",
                fencing_token=self.token,
                host_wait_s=self.host_wait,
                finalized_wall_time=time.time(),
            ),
        )
        fd = os.open(self.out, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
