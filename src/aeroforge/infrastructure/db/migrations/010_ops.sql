CREATE TABLE ops_history (
    event TEXT PRIMARY KEY CHECK (event IN ('backup', 'restore_test')),
    completed_at TEXT NOT NULL
);

ALTER TABLE tasks ADD COLUMN quarantined INTEGER NOT NULL DEFAULT 0 CHECK (quarantined IN (0, 1));
