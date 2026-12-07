"""Online SQLite and content-addressed backup, verification, and restore."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict

from aeroforge.application.artifacts import ArtifactService
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS, IntegrityError
from aeroforge.infrastructure.db import LATEST_SCHEMA_VERSION, connect, schema_version
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.ops._storage import checked_path, fsync_path, read_db, record_event, utc_now
from aeroforge.ops.retention import backup_root, read_pins, retain_locked, write_pins

DATABASE_NAME = "state.sqlite3"


class BackupManifest(TypedDict):
    created_at: str
    db_sha256: str
    objects: list[str]
    schema_version: int


def _file_hash(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _inventory(
    connection: sqlite3.Connection, cas: FileSystemCAS, version: int,
) -> tuple[list[str], list[tuple[str, int]]]:
    objects: set[str] = set()
    revisions: list[tuple[str, int]] = []
    if version >= 3:
        for artifact, revision, content, manifest in connection.execute(
            "SELECT artifact_id, revision, content_sha256, manifest_json FROM artifact_revisions",
        ):
            metadata = json.loads(manifest)
            inputs = metadata.get("input_artifact_hashes") if isinstance(metadata, dict) else None
            if not isinstance(inputs, list) or any(not isinstance(item, str) for item in inputs):
                raise IntegrityError("Invalid input artifact hashes")
            objects.update((content, *inputs))
            revisions.append((artifact, revision))
    if version >= 4:
        objects.update(row[0] for row in connection.execute("SELECT content_sha256 FROM source_versions"))
    if version >= 5:
        objects.update(row[0] for row in connection.execute(
            "SELECT answer_sha256 FROM slice_runs WHERE answer_sha256 IS NOT NULL",
        ))
        objects.update(row[0] for row in connection.execute(
            """
            SELECT sha256 FROM requirement_versions JOIN slice_runs USING (project_id)
            WHERE id IN (project_id || ':workflow', project_id || ':frozen-requirement')
            """,
        ))
    # Generic requirements can store an external fingerprint or refer to local content.
    for (digest,) in connection.execute("SELECT DISTINCT sha256 FROM requirement_versions"):
        if digest not in objects and isinstance(digest, str):
            try:
                cas.path_for(digest)
            except ValueError:
                continue
            try:
                with cas.open_object(digest):
                    objects.add(digest)
            except FileNotFoundError:
                pass
    return sorted(objects), revisions


def _check_state(
    connection: sqlite3.Connection, cas: FileSystemCAS, manifest: BackupManifest,
) -> None:
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise IntegrityError("SQLite backup failed integrity_check")
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise IntegrityError("SQLite backup has invalid foreign keys")
    version = schema_version(connection)
    if not 1 <= version <= LATEST_SCHEMA_VERSION or version != manifest["schema_version"]:
        raise IntegrityError(f"Unexpected backup schema version {version}")
    objects, revisions = _inventory(connection, cas, version)
    if objects != manifest["objects"]:
        raise IntegrityError("Backup object inventory does not match SQLite references")
    for digest in objects:
        cas.verify(digest)
    artifacts = ArtifactService(SqliteArtifactRepository(connection), cas)
    for artifact, revision in revisions:
        artifacts.verify_revision(artifact, revision)


def _copy_objects(source: FileSystemCAS, destination: FileSystemCAS, objects: list[str]) -> None:
    for digest in objects:
        with source.open_object(digest) as content:
            destination.put_stream(content, expected=digest)


def backup(
    data_dir: str | Path, destination: str | Path, *, keep: int | None = None,
    database: str | Path | None = None,
) -> Path:
    """Publish a verified snapshot and optionally apply retention."""
    if keep is not None and keep < 1:
        raise ValueError("Keep must be at least one")
    data = checked_path(data_dir)
    source_db = checked_path(database if database is not None else data / DATABASE_NAME)
    with backup_root(destination, create=True) as (root, root_fd):
        if not os.listdir(root_fd):
            write_pins(root, set())
            os.fsync(root_fd)
        if keep is not None:
            read_pins(root_fd)
        created_at = datetime.now(UTC)
        target = root / created_at.strftime("%Y%m%dT%H%M%S.%fZ")
        with TemporaryDirectory(prefix=".backup-", dir=root) as staging:
            stage = Path(staging)
            snapshot = stage / DATABASE_NAME
            source_cas = FileSystemCAS(data)
            stage_cas = FileSystemCAS(stage)
            with closing(read_db(source_db)) as source, closing(sqlite3.connect(snapshot)) as copy:
                source.backup(copy)
                copy.execute("PRAGMA journal_mode = DELETE")
                version = schema_version(copy)
                objects, _ = _inventory(copy, source_cas, version)
                _copy_objects(source_cas, stage_cas, objects)
                manifest = BackupManifest(
                    created_at=created_at.isoformat(), db_sha256=_file_hash(snapshot),
                    objects=objects, schema_version=version,
                )
                _check_state(copy, stage_cas, manifest)
            manifest_path = stage / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            fsync_path(snapshot)
            fsync_path(manifest_path)
            fsync_path(stage, directory=True)
            os.rename(stage, target)
            os.fsync(root_fd)
        with closing(connect(source_db)) as connection:
            record_event(connection, "backup", manifest["created_at"])
        if keep is not None:
            retain_locked(root, root_fd, keep, read_pins(root_fd))
    return target


def _read_manifest(snapshot: Path) -> BackupManifest:
    raw = json.loads(checked_path(snapshot / "manifest.json").read_text(encoding="utf-8"))
    if (
        not isinstance(raw, dict) or not isinstance(raw.get("created_at"), str)
        or not isinstance(raw.get("db_sha256"), str) or type(raw.get("schema_version")) is not int
        or not isinstance(raw.get("objects"), list)
        or any(not isinstance(digest, str) for digest in raw["objects"])
    ):
        raise IntegrityError("Invalid backup manifest")
    if datetime.fromisoformat(raw["created_at"]).tzinfo is None:
        raise IntegrityError("Backup creation time requires a timezone")
    return BackupManifest(
        created_at=raw["created_at"], db_sha256=raw["db_sha256"],
        schema_version=raw["schema_version"], objects=raw["objects"],
    )


def restore(snapshot: str | Path, data_dir: str | Path) -> BackupManifest:
    """Verify a staged restore before publishing it into an empty directory."""
    source = checked_path(snapshot)
    target = checked_path(data_dir)
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError(f"Restore requires an empty data directory: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = _read_manifest(source)
    with TemporaryDirectory(prefix=".restore-", dir=target.parent) as staging:
        stage = Path(staging)
        restored_db = stage / DATABASE_NAME
        with checked_path(source / DATABASE_NAME).open("rb") as original, restored_db.open("wb") as copy:
            digest = hashlib.sha256()
            while chunk := original.read(1024 * 1024):
                copy.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != manifest["db_sha256"]:
            raise IntegrityError("Backup SQLite SHA-256 does not match manifest")
        cas = FileSystemCAS(stage)
        _copy_objects(FileSystemCAS(source), cas, manifest["objects"])
        with closing(read_db(restored_db, immutable=True)) as connection:
            _check_state(connection, cas, manifest)
        with closing(connect(restored_db)) as connection:
            record_event(connection, "backup", manifest["created_at"])
            record_event(connection, "restore_test", utc_now())
        fsync_path(restored_db)
        fsync_path(stage, directory=True)
        # Renaming a directory over an existing non-empty directory fails atomically.
        os.replace(stage, target)
        fsync_path(target.parent, directory=True)
    return manifest


def verify_backup(snapshot: str | Path, *, database: str | Path | None = None) -> BackupManifest:
    """Exercise restore into a temporary directory and record success in the live DB if supplied."""
    with TemporaryDirectory(prefix="aeroforge-verify-") as temporary:
        manifest = restore(snapshot, Path(temporary) / "restored")
    if database is not None:
        live_db = checked_path(database)
        if not live_db.is_file():
            raise FileNotFoundError(live_db)
        with closing(connect(live_db)) as connection:
            record_event(connection, "restore_test", utc_now())
    return manifest
