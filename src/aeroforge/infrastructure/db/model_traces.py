"""SQLite writer for model call traces."""

import sqlite3

from aeroforge.domain.model import ModelCallTrace


class SqliteModelTraces:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def write(self, record: ModelCallTrace) -> None:
        self.connection.execute(
            """INSERT INTO model_traces (
                task_id, attempt, request_hash, registry_sha256, profile, provider, model_id,
                revision, observed_revision, latency_ms, provider_latency_ms,
                estimated_input_tokens, input_tokens, output_tokens, outcome
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                record.trace.task_id, record.trace.attempt, record.request_hash,
                record.registry_sha256, record.profile.profile, record.profile.provider,
                record.profile.model_id, record.profile.revision, record.observed_revision,
                record.latency_ms, record.provider_latency_ms, record.estimated_input_tokens,
                record.usage.input_tokens, record.usage.output_tokens, record.outcome,
            ),
        )
