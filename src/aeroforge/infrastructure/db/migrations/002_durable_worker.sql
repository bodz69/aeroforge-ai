ALTER TABLE tasks ADD COLUMN available_at REAL NOT NULL DEFAULT 0;
ALTER TABLE tasks ADD COLUMN max_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts > 0);
ALTER TABLE tasks ADD COLUMN last_error TEXT;
ALTER TABLE tasks ADD COLUMN cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0, 1));

CREATE INDEX tasks_state_available ON tasks (state, available_at);
CREATE INDEX tasks_state_lease ON tasks (state, lease_until);

CREATE TABLE task_effects (
    task_id TEXT NOT NULL REFERENCES tasks(id),
    idempotency_key TEXT NOT NULL,
    fencing_token INTEGER NOT NULL,
    PRIMARY KEY (task_id, idempotency_key)
);
