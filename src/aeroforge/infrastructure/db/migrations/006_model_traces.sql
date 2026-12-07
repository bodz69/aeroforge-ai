CREATE TABLE model_traces (
    id INTEGER PRIMARY KEY,
    task_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    request_hash TEXT NOT NULL,
    registry_sha256 TEXT NOT NULL,
    profile TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    observed_revision TEXT,
    latency_ms REAL NOT NULL,
    provider_latency_ms REAL,
    estimated_input_tokens INTEGER NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    outcome TEXT NOT NULL
);
CREATE INDEX model_traces_task_attempt ON model_traces (task_id, attempt);
