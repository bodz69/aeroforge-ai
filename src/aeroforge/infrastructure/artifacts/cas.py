"""Durable filesystem storage keyed by SHA-256."""

import hashlib
import io
import os
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from uuid import uuid4

from aeroforge.domain.artifact import IntegrityError as IntegrityError

_HASH = re.compile(r"[0-9a-f]{64}")
_CHUNK_SIZE = 1024 * 1024
_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _check_digest(actual: str, expected: str) -> None:
    if actual != expected:
        raise IntegrityError(f"Expected content SHA-256 {expected}, got {actual}")


class FileSystemCAS:
    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir).resolve()

    def path_for(self, content_sha256: str) -> Path:
        if _HASH.fullmatch(content_sha256) is None:
            raise ValueError("Expected a lowercase, 64-character SHA-256 hash")
        root = self.data_dir / "cas" / "sha256"
        return root / content_sha256[:2] / content_sha256[2:4] / content_sha256

    @contextmanager
    def _directory(self, path: Path, *, create: bool = False) -> Iterator[int]:
        if create:
            self.data_dir.mkdir(parents=True, exist_ok=True)
        with ExitStack() as stack:
            parent = os.open(self.data_dir, _DIRECTORY_FLAGS)
            stack.callback(os.close, parent)
            for part in path.parent.relative_to(self.data_dir).parts:
                if create:
                    with suppress(FileExistsError):
                        os.mkdir(part, dir_fd=parent)
                    # A concurrent writer may have just created this entry.
                    os.fsync(parent)
                parent = os.open(part, _DIRECTORY_FLAGS, dir_fd=parent)
                stack.callback(os.close, parent)
            yield parent

    def put(self, content: bytes | str | os.PathLike[str]) -> Path:
        """Stream content into the store and return its immutable object path."""
        with io.BytesIO(content) if isinstance(content, bytes) else open(content, "rb") as source:
            return self.put_stream(source)

    def put_stream(self, source: io.BufferedIOBase, expected: str | None = None) -> Path:
        """Store a seekable stream, optionally requiring a known content hash."""
        actual = hashlib.file_digest(source, "sha256").hexdigest()
        if expected is not None:
            _check_digest(actual, expected)
        path = self.path_for(actual)
        source.seek(0)
        with self._directory(path, create=True) as directory:
            try:
                with self._open_object(directory, path.name) as existing:
                    _check_digest(hashlib.file_digest(existing, "sha256").hexdigest(), path.name)
            except FileNotFoundError:
                self._publish(source, directory, path.name)
            os.fsync(directory)
        return path

    @contextmanager
    def open_object(self, content_sha256: str) -> Iterator[io.BufferedIOBase]:
        """Open an object without following symlinks. The caller verifies its hash."""
        path = self.path_for(content_sha256)
        with self._directory(path) as directory, self._open_object(directory, path.name) as source:
            yield source

    @staticmethod
    def _publish(source: io.BufferedIOBase, directory: int, name: str) -> None:
        temporary = f".{uuid4().hex}.tmp"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            try:
                digest = hashlib.sha256()
                while chunk := source.read(_CHUNK_SIZE):
                    pending = memoryview(chunk)
                    while pending:
                        written = os.write(fd, pending)
                        if not written:
                            raise OSError("CAS write made no progress")
                        pending = pending[written:]
                    digest.update(chunk)
                # A source path can change between the hashing and writing passes.
                _check_digest(digest.hexdigest(), name)
                os.fchmod(fd, 0o444)
                os.fsync(fd)
            finally:
                os.close(fd)
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=directory)

    @staticmethod
    def _open_object(directory: int, name: str) -> io.BufferedReader:
        return os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory), "rb")

    def get(self, content_sha256: str) -> bytes:
        with self.open_object(content_sha256) as source:
            content = source.read()
        _check_digest(hashlib.sha256(content).hexdigest(), content_sha256)
        return content

    def verify(self, content_sha256: str) -> None:
        """Verify an object without loading its bytes into memory."""
        with self.open_object(content_sha256) as source:
            _check_digest(hashlib.file_digest(source, "sha256").hexdigest(), content_sha256)
