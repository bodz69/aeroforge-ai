ALTER TABLE audit_events RENAME TO task_audit_events_v6;

CREATE TABLE audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT REFERENCES tasks(id),
    from_state TEXT,
    to_state TEXT,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    event_type TEXT NOT NULL DEFAULT 'task.transition',
    project_id TEXT,
    requested_task_id TEXT,
    tool TEXT,
    idempotency_key TEXT,
    request_sha256 TEXT,
    policy_sha256 TEXT,
    execution_reserved INTEGER NOT NULL DEFAULT 0 CHECK (execution_reserved IN (0, 1)),
    outcome TEXT,
    output TEXT,
    CHECK (
        (event_type = 'task.transition' AND task_id IS NOT NULL
         AND from_state IS NOT NULL AND to_state IS NOT NULL)
        OR
        (event_type = 'tool.call' AND project_id IS NOT NULL AND requested_task_id IS NOT NULL
         AND tool IS NOT NULL AND policy_sha256 IS NOT NULL AND outcome IS NOT NULL)
    )
);

INSERT INTO audit_events (id, task_id, from_state, to_state, actor, created_at)
SELECT id, task_id, from_state, to_state, actor, created_at FROM task_audit_events_v6;

DROP TABLE task_audit_events_v6;

CREATE UNIQUE INDEX tool_executions_key ON audit_events (requested_task_id, idempotency_key)
WHERE execution_reserved = 1;

CREATE INDEX tool_executions_quota ON audit_events (requested_task_id, tool)
WHERE execution_reserved = 1;

CREATE TABLE project_tool_acl (
    project_id TEXT NOT NULL REFERENCES projects(id),
    role TEXT NOT NULL,
    PRIMARY KEY (project_id, role)
);

CREATE TABLE approvals (
    project_id TEXT NOT NULL REFERENCES projects(id),
    task_id TEXT NOT NULL REFERENCES tasks(id),
    tool TEXT NOT NULL,
    request_sha256 TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    PRIMARY KEY (project_id, task_id, tool, request_sha256)
);
