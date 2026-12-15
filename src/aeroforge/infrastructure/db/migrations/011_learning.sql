CREATE TABLE learning_episodes (
    episode_id TEXT PRIMARY KEY NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    family TEXT NOT NULL,
    split TEXT NOT NULL,
    lang TEXT NOT NULL,
    task_json TEXT NOT NULL,
    outcome_json TEXT,
    grade_json TEXT,
    pass_strict INTEGER CHECK (pass_strict IN (0, 1)),
    pass_relaxed INTEGER CHECK (pass_relaxed IN (0, 1)),
    error_labels_json TEXT,
    lessons_digest TEXT,
    tier TEXT NOT NULL CHECK (tier IN ('A', 'B')),
    flight_task_id TEXT,
    flight_verdict TEXT,
    model_revision TEXT
);
CREATE INDEX learning_family_finished ON learning_episodes(family, finished_at);

CREATE TABLE aero_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('info', 'success', 'warn', 'error')),
    type TEXT NOT NULL,
    text TEXT NOT NULL,
    ref TEXT
);
CREATE TRIGGER aero_events_no_update BEFORE UPDATE ON aero_events
BEGIN
    SELECT RAISE(ABORT, 'Aero events are append-only');
END;
CREATE TRIGGER aero_events_no_delete BEFORE DELETE ON aero_events
BEGIN
    SELECT RAISE(ABORT, 'Aero events are append-only');
END;
CREATE TRIGGER aero_events_no_replace BEFORE INSERT ON aero_events
WHEN EXISTS (SELECT 1 FROM aero_events WHERE event_id = NEW.event_id)
BEGIN
    SELECT RAISE(ABORT, 'Aero events are append-only');
END;

CREATE TABLE aero_status (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    mode TEXT NOT NULL CHECK (mode IN ('IDLE', 'LEARNING', 'USER_TASK', 'EVALUATING')),
    ref TEXT,
    kind TEXT,
    family TEXT,
    goal TEXT,
    stage TEXT,
    stage_started_at TEXT,
    stages_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE eval_runs (
    exp_id TEXT PRIMARY KEY NOT NULL,
    split TEXT NOT NULL,
    condition TEXT NOT NULL,
    root TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
