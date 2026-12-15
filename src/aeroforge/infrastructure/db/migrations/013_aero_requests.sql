ALTER TABLE learning_episodes ADD COLUMN skill TEXT NOT NULL DEFAULT 'plan';
ALTER TABLE eval_runs ADD COLUMN skill TEXT NOT NULL DEFAULT 'plan';
ALTER TABLE uav_lesson_meta ADD COLUMN skill TEXT NOT NULL DEFAULT 'plan';
ALTER TABLE aero_status ADD COLUMN skill TEXT;
ALTER TABLE aero_status ADD COLUMN request_id TEXT;
CREATE INDEX learning_skill_finished ON learning_episodes(skill, finished_at);
CREATE INDEX learning_skill_family ON learning_episodes(skill, family, finished_at);

CREATE TABLE aero_requests (
    request_id TEXT PRIMARY KEY NOT NULL,
    skill TEXT NOT NULL,
    text TEXT NOT NULL,
    input_json TEXT NOT NULL,
    fly INTEGER NOT NULL CHECK (fly IN (0, 1)),
    status TEXT NOT NULL CHECK (status IN ('QUEUED','RUNNING','DONE','FAILED','REJECTED')),
    output_json TEXT,
    safety_json TEXT,
    summary TEXT,
    flight_task_id TEXT,
    error TEXT,
    submitted_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    retried INTEGER NOT NULL DEFAULT 0 CHECK (retried IN (0, 1))
);
CREATE INDEX aero_request_queue ON aero_requests(status, created_at);
CREATE INDEX aero_request_flight ON aero_requests(flight_task_id);
