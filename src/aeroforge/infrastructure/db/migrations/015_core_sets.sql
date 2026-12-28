CREATE TABLE core_param_sets (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    inputs TEXT NOT NULL,
    digest TEXT NOT NULL,
    saved_by TEXT NOT NULL,
    saved_at TEXT NOT NULL,
    last_trial TEXT
);
CREATE TRIGGER core_sets_no_update BEFORE UPDATE ON core_param_sets
BEGIN
    SELECT RAISE(ABORT, 'Saved sets are append-only');
END;
CREATE TRIGGER core_sets_no_delete BEFORE DELETE ON core_param_sets
BEGIN
    SELECT RAISE(ABORT, 'Saved sets are append-only');
END;
