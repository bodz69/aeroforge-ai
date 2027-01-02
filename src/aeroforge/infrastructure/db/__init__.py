"""SQLite connections and schema migrations."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_MIGRATIONS = (
    "001_init", "002_durable_worker", "003_artifacts", "004_knowledge", "005_slice", "006_model_traces",
    "007_tool_gateway", "008_sim_leases", "009_lessons", "010_ops", "011_learning", "012_lesson_mining",
    "013_aero_requests", "014_open_skills", "015_core_sets", "016_missions", "017_care_skills",
)
LATEST_SCHEMA_VERSION = len(_MIGRATIONS)
_MIGRATIONS_DIR = Path(__file__).with_name("migrations")


def connect(path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("PRAGMA foreign_keys = ON")
    except BaseException:
        connection.close()
        raise
    return connection


@contextmanager
def write_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE")
    with connection:
        yield


def _apply_sql(connection: sqlite3.Connection, filename: str) -> None:
    # executescript would implicitly commit the transaction before applying the SQL.
    statement = ""
    for line in (_MIGRATIONS_DIR / filename).read_text(encoding="utf-8").splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError(f"Incomplete SQL statement in {filename}")


def schema_version(connection: sqlite3.Connection) -> int:
    (version,) = connection.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()
    return int(version)


def migrate(connection: sqlite3.Connection, target_version: int = LATEST_SCHEMA_VERSION) -> None:
    """Migrate to the requested schema version. Version zero removes application tables."""
    if not 0 <= target_version <= len(_MIGRATIONS):
        raise ValueError(f"Unknown target schema version {target_version}")

    with write_transaction(connection):
        connection.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)")
        current_version = schema_version(connection)
        if current_version > len(_MIGRATIONS):
            raise ValueError(f"Database schema version {current_version} is newer than supported")

        for version in range(current_version, target_version, -1):
            _apply_sql(connection, f"{_MIGRATIONS[version - 1]}.down.sql")
            connection.execute("DELETE FROM schema_version WHERE version = ?", (version,))

        for version in range(current_version + 1, target_version + 1):
            _apply_sql(connection, f"{_MIGRATIONS[version - 1]}.sql")
            connection.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
