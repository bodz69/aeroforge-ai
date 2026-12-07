"""Pinned backup retention with atomic index updates and bounded deletion."""

import fcntl
import json
import os
import re
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from aeroforge.ops._storage import checked_path

INDEX_NAME = "retention.json"
_BACKUP_NAME = re.compile(r"[0-9]{8}T[0-9]{6}\.[0-9]{6}Z")


@contextmanager
def backup_root(path: str | Path, *, create: bool = False) -> Iterator[tuple[Path, int]]:
    root = checked_path(path)
    if create:
        root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield root, fd
    finally:
        os.close(fd)


def read_pins(root_fd: int) -> set[str]:
    fd = os.open(INDEX_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
    with os.fdopen(fd, encoding="utf-8") as source:
        index = json.load(source)
    if not isinstance(index, dict) or not isinstance(index.get("pinned"), list):
        raise ValueError("Invalid backup retention index")
    pins = index["pinned"]
    if any(not isinstance(pin, str) or not _BACKUP_NAME.fullmatch(pin) for pin in pins):
        raise ValueError("Invalid backup pin")
    return set(pins)


def write_pins(root: Path, pins: set[str]) -> None:
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({"pinned": sorted(pins)}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, root / INDEX_NAME)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def set_pins(destination: str | Path, pins: set[str]) -> None:
    """Atomically set the backup names which retention must preserve."""
    if any(not _BACKUP_NAME.fullmatch(pin) for pin in pins):
        raise ValueError("Invalid backup pin")
    with backup_root(destination, create=True) as (root, root_fd):
        write_pins(root, pins)
        os.fsync(root_fd)


def _raise_walk_error(error: OSError) -> None:
    raise error


def _check_candidate(root: Path, candidate: Path, root_fd: int) -> None:
    real_root = os.path.realpath(root)
    real_candidate = os.path.realpath(candidate)
    if (
        real_root != str(root) or real_candidate != str(candidate)
        or os.path.commonpath((real_root, real_candidate)) != real_root
        or real_candidate == real_root or not os.path.samestat(root.stat(), os.fstat(root_fd))
    ):
        raise ValueError(f"Unsafe retention path: {candidate}")


def retain_locked(root: Path, root_fd: int, keep: int, pins: set[str]) -> list[Path]:
    names = []
    with os.scandir(root_fd) as entries:
        for entry in entries:
            if _BACKUP_NAME.fullmatch(entry.name):
                if not entry.is_dir(follow_symlinks=False):
                    raise ValueError(f"Invalid backup directory: {entry.name}")
                names.append(entry.name)
    candidates = [root / name for name in sorted(names, reverse=True)[keep:] if name not in pins]
    for candidate in candidates:
        _check_candidate(root, candidate, root_fd)
        for directory, subdirs, files in os.walk(candidate, onerror=_raise_walk_error):
            for entry_name in (*subdirs, *files):
                if (Path(directory) / entry_name).is_symlink():
                    raise ValueError(f"Symlink in backup directory: {candidate}")
    for candidate in candidates:
        _check_candidate(root, candidate, root_fd)
        # The descriptor-based stdlib implementation protects against symlink swaps.
        shutil.rmtree(candidate.name, dir_fd=root_fd)
    os.fsync(root_fd)
    return candidates


def prune_backups(destination: str | Path, keep: int) -> list[Path]:
    if keep < 1:
        raise ValueError("Keep must be at least one")
    with backup_root(destination) as (root, root_fd):
        return retain_locked(root, root_fd, keep, read_pins(root_fd))
