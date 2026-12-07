CREATE TABLE projects (
    id TEXT PRIMARY KEY NOT NULL
);

CREATE TABLE requirement_versions (
    id TEXT PRIMARY KEY NOT NULL,
    project_id TEXT NOT NULL REFERENCES projects(id),
    frozen INTEGER NOT NULL DEFAULT 0 CHECK (frozen IN (0, 1)),
    sha256 TEXT NOT NULL,
    UNIQUE (project_id, id)
);

CREATE TABLE tasks (
    id TEXT PRIMARY KEY NOT NULL,
    project_id TEXT NOT NULL REFERENCES projects(id),
    requirement_version_id TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'DRAFT' CHECK (state IN (
        'DRAFT', 'READY', 'LEASED', 'RUNNING', 'VERIFYING', 'COMPLETED', 'FAILED',
        'WAITING_APPROVAL', 'RETRY_WAIT', 'DEAD_LETTER', 'CANCELLING', 'CANCELLED', 'INTERRUPTED'
    )),
    lease_owner TEXT,
    lease_until TEXT,
    fencing_token INTEGER NOT NULL DEFAULT 0,
    attempt INTEGER NOT NULL DEFAULT 0,
    idempotency_key TEXT NOT NULL UNIQUE,
    FOREIGN KEY (project_id, requirement_version_id) REFERENCES requirement_versions(project_id, id)
);

CREATE TABLE task_attempts (
    task_id TEXT NOT NULL REFERENCES tasks(id),
    attempt INTEGER NOT NULL,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT,
    PRIMARY KEY (task_id, attempt)
);

CREATE TABLE audit_events (
    id INTEGER PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    from_state TEXT NOT NULL,
    to_state TEXT NOT NULL,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    dispatched_at TEXT
);
