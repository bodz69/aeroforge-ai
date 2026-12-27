"""Ground transport, transcript and durable evidence publication."""

import json
import os
import time
import zlib
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile
from types import TracebackType
from typing import BinaryIO

from aeroforge.application.core_admission import Admitted, Row
from aeroforge.domain.core_release import digest
from aeroforge.domain.uav import canonical_contract_json as encode


class Recorder:
    def __init__(self, out: Path, experiment: Admitted, token: int):
        data = experiment.data
        self.out, self.token = out, token
        self.identity = dict(
            run_id=data["experiment_id"], experiment_contract_sha256=experiment.sha256
        )
        self.bindings = dict(
            **self.identity,
            simulator=data["simulator"],
            environment=data["environment"],
        )
        self.references = dict(
            policy_sha256=data["policy_ref"]["sha256"],
            verifier_sha256=data["verifier_ref"]["sha256"],
        )
        self.files: dict[str, BinaryIO] = {}
        self.stack = ExitStack()
        self.seq = [0, 0]
        self.samples: list[list[float]] = []
        self.horizontal: list[list[float]] = []
        self.wh = 0.0
        self.t = 0.0
        self.lifecycle = "INTERRUPTED"

    def __enter__(self) -> "Recorder":
        self.out.mkdir(exist_ok=True, parents=True)
        if (self.out / "manifest.json").exists():
            raise FileExistsError("Already finalized")
        with ExitStack() as stack:
            for name in (
                "telemetry.jsonl",
                "events.jsonl",
                "ground_truth.json",
                "aerolink.jsonl",
            ):
                self.files[name] = stack.enter_context((self.out / name).open("xb"))
            self.stack = stack.pop_all()
        return self

    def frame(self, kind: str, body: Row) -> bytes:
        side = int(kind not in ("HEARTBEAT", "COMMAND"))
        payload = dict(
            version=1, seq=self.seq[side], sim_s=self.t, type=kind, body=body
        )
        self.seq[side] += 1
        raw = encode(dict(payload, crc32=zlib.crc32(encode(payload))))
        self.files["aerolink.jsonl"].write(raw + b"\n")
        return raw

    def event(self, step: str, state: str, **extra: object) -> None:
        row = dict(
            **self.identity,
            step=step,
            state=state,
            sim_s=self.t,
            wall_time=time.time(),
            **extra,
        )
        self.files["events.jsonl"].write(encode(row) + b"\n")
        self.frame("EVENT", row)

    def sample(self, row: Row) -> None:
        row.update(self.identity, sim_s=self.t, t=self.t)
        self.samples.append([self.t, row["north"], row["east"], row["rel_alt"]])
        self.files["telemetry.jsonl"].write(encode(row) + b"\n")
        self.frame("TELEMETRY", row)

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
                samples=self.samples,
                horizontal=self.horizontal,
                elapsed_s=self.t,
                energy_wh=self.wh,
            )
            self.files["ground_truth.json"].write(encode(truth) + b"\n")
            for stream in self.files.values():
                stream.flush()
                os.fsync(stream.fileno())
        artifacts = []
        for name in self.files:
            raw = (self.out / name).read_bytes()
            artifacts.append(dict(name=name, bytes=len(raw), sha256=digest(raw)))
        sources = {
            p.name: digest(p.read_bytes())
            for p in sorted(Path(__file__).parent.glob("*.py"))
        }
        manifest = dict(
            **self.bindings,
            **self.references,
            artifacts=artifacts,
            runner_sha256=digest(encode(sources)),
            lifecycle=self.lifecycle,
            status="FINALIZED",
            fencing_token=self.token,
            finalized_wall_time=time.time(),
        )
        with NamedTemporaryFile("w", dir=self.out, delete=False) as temp:
            json.dump(manifest, temp, allow_nan=False)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, self.out / "manifest.json")
        fd = os.open(self.out, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
