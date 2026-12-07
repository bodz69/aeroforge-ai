"""Manage a single digest-pinned SITL container on its host."""

import fcntl
import json
import os
import re
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.domain.uav import SimulatorBusy

DockerCall = Callable[[list[str], float], str]
StopAllowed = Callable[[str, int], bool]
HOST_LOCK = Path("/tmp/aeroforge-sitl-14540.lock")


def docker_call(args: list[str], timeout_s: float) -> str:
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True, timeout=timeout_s,
    ).stdout.strip()


@contextmanager
def exclusive_host(lock_path: Path) -> Iterator[None]:
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SimulatorBusy("The local SITL port is leased") from exc
        yield
    finally:
        os.close(fd)


class SitlContainer:
    def __init__(self, run_id: str, token: int, docker: DockerCall) -> None:
        self.run_id = run_id
        self.token = token
        self.docker = docker
        self.container_id: str | None = None

    def image(self, digest: str, timeout: Callable[[], float]) -> str:
        if self.docker(["ps", "-q", "--filter", "label=aeroforge.run"], timeout()).strip():
            raise SimulatorBusy("A managed SITL container is still running on this host")
        images = self.docker(["image", "ls", "--digests", "--format", "{{.Repository}} {{.Digest}}"], timeout())
        refs = sorted({
            f"{repo}@{digest}"
            for line in images.splitlines()
            for repo, _, listed_digest in [line.partition(" ")]
            if repo != "<none>" and listed_digest == digest
        })
        if not refs:
            raise RuntimeError(f"No local image has digest {digest}")
        ref = refs[0]
        repo_digests = json.loads(self.docker(
            ["image", "inspect", "--format", "{{json .RepoDigests}}", ref], timeout(),
        ))
        if not isinstance(repo_digests, list) or ref not in repo_digests:
            raise RuntimeError("Local Docker image inspection did not confirm the pinned digest")
        return ref

    def start(self, image: str, world: str, timeout: float) -> str:
        with TemporaryDirectory(prefix="aeroforge-sitl-") as temp:
            cidfile = Path(temp) / "cid"
            try:
                container_id = self.docker([
                    "run", "-t", "--rm", "-d", "--name", f"af-sitl-{self.run_id}",
                    "--label", f"aeroforge.run={self.run_id}", "--label", f"aeroforge.token={self.token}",
                    "--network", "host", "--log-opt", "max-size=10m", "--pull=never",
                    "--cidfile", str(cidfile), "-e", "PX4_SIM_MODEL=gz_x500",
                    "-e", f"PX4_GZ_WORLD={world}", "-e", "GZ_IP=127.0.0.1", "-e", "HEADLESS=1", image,
                ], timeout).strip()
            except (Exception, KeyboardInterrupt):
                # The CLI can fail after Docker creates the container. Its CID file
                # identifies that attempt even if stdout never reached the runner.
                if cidfile.is_file():
                    self.container_id = self._exact_id(cidfile.read_text().strip())
                raise
            self.container_id = self._exact_id(container_id)
            return self.container_id

    def stop(self, stop_allowed: StopAllowed | None) -> None:
        container_id = self.container_id
        if container_id is None:
            return
        try:
            raw = self.docker(["container", "inspect", container_id], 5)
        except subprocess.CalledProcessError as exc:
            if not self._already_removed(exc, container_id):
                raise
            return
        (info,) = json.loads(raw)
        labels = info["Config"]["Labels"] or {}
        if (
            info["Id"] != container_id
            or labels.get("aeroforge.run") != self.run_id
            or labels.get("aeroforge.token") != str(self.token)
        ):
            raise RuntimeError("SITL container identity or ownership labels differ")
        if stop_allowed is not None and not stop_allowed(self.run_id, self.token):
            raise RuntimeError("Simulator lease is no longer current")
        try:
            self.docker(["stop", "--time", "5", container_id], 15)
        except subprocess.CalledProcessError as exc:
            if not self._already_removed(exc, container_id):
                raise

    @staticmethod
    def _already_removed(error: subprocess.CalledProcessError, container_id: str) -> bool:
        return any(line.strip() in {
            f"Error: No such container: {container_id}",
            f"Error: No such object: {container_id}",
            f"Error response from daemon: No such container: {container_id}",
        } for line in (error.stderr or "").splitlines())

    @staticmethod
    def _exact_id(value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", value):
            raise RuntimeError("Docker did not return a full container ID")
        return value
